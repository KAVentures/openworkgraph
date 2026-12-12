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
loopback endpoint, independently check synthetic completion compatibility:

    python -m shared.local_model_readiness --model YOUR_LOCAL_MODEL_ID --port YOUR_LOCAL_PORT --confirm-synthetic-probe

See [local model proposal adapter](../../docs/AI_IMPLEMENTATION_LOCAL_MODEL.md)
for the separately confirmed evidence-linked proposal flow. These two
preflights do not establish that the model can dispatch MCP tools, that a
particular third-party host is compatible, or that inference is offline.
Use the existing explicit client connection mechanism for actual evidence
access. Neither check installs or downloads a model.
