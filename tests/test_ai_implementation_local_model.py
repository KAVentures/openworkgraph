import copy
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from shared import ai_implementation_local_model as adapter
from shared.ai_implementation_review import prepare, review
from test_ai_implementation_review import source, proposal

MODEL = 'local-test:1'


def response(sources):
    p = proposal(sources)
    p['author_model'] = MODEL
    return {'model': MODEL, 'choices': [{'finish_reason': 'stop', 'message': {'role': 'assistant', 'content': json.dumps(p)}}],
            'usage': {'prompt_tokens': 123, 'completion_tokens': 45, 'total_tokens': 168}}


@pytest.fixture
def endpoint():
    servers = []
    def start(reply=None, status=200, raw=None, catalog=None):
        requests = []
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append((self.path, dict(self.headers), None))
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Location', 'http://example.invalid/')
                self.end_headers()
                self.wfile.write(json.dumps(catalog).encode())

            def do_POST(self):
                requests.append((self.path, dict(self.headers), json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Location', 'http://example.invalid/')
                self.end_headers()
                try:
                    self.wfile.write(raw if raw is not None else json.dumps(reply).encode())
                except BrokenPipeError:
                    pass
            def log_message(self, *_): pass
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        servers.append((server, thread))
        return server.server_port, requests
    yield start
    for server, thread in servers:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_real_loopback_request_and_exact_proposal_review(endpoint):
    sources = [source(True)]
    port, requests = endpoint(response(sources))
    p, receipt = adapter.propose(sources, model=MODEL, port=port, confirm_local_inference=True, json_mode=True)
    assert len(requests) == 1
    path, headers, body = requests[0]
    assert path == '/v1/chat/completions'
    assert 'Authorization' not in headers
    assert body['model'] == MODEL and body['stream'] is False
    assert body['response_format'] == {'type': 'json_object'}
    assert 'tools' not in body and 'tool_choice' not in body
    assert json.loads(body['messages'][1]['content']) == prepare(sources)
    assert receipt['proposal_sha256'] == review(sources, p)['proposal_sha256']
    assert receipt['usage']['total_tokens'] == 168
    for field in ('inference_location_verified', 'model_identity_independently_verified', 'actual_cost_verified', 'execution_authorized', 'semantic_correctness_verified'):
        assert receipt[field] is False


def test_no_request_without_confirmation_or_invalid_inputs(endpoint):
    port, requests = endpoint(response([source()]))
    for options in ({}, {'confirm_local_inference': True, 'max_context_bytes': 1},
                    {'confirm_local_inference': True, 'max_output_tokens': 999999}):
        with pytest.raises(ValueError):
            adapter.propose([source()], model=MODEL, port=port, **options)
    assert not requests


@pytest.mark.parametrize('bad', ['identity', 'partial', 'tools', 'refusal', 'invented_ref', 'stale_packet', 'author', 'bad_json', 'duplicate'])
def test_rejects_bad_provider_response(endpoint, bad):
    sources = [source()]
    reply = response(sources)
    message = reply['choices'][0]['message']
    p = json.loads(message['content'])
    if bad == 'identity': reply['model'] = 'another-model'
    elif bad == 'partial': reply['choices'][0]['finish_reason'] = 'length'
    elif bad == 'tools': message['tool_calls'] = [{'id': 'anything'}]
    elif bad == 'refusal': message['refusal'] = 'denied'
    elif bad == 'invented_ref': p['outcome']['evidence_refs'] = ['made-up']
    elif bad == 'stale_packet': p['packet_sha256'] = '0'*64
    elif bad == 'author': p['author_model'] = 'another-model'
    message['content'] = json.dumps(p)
    if bad == 'bad_json': message['content'] = 'not JSON'
    if bad == 'duplicate': message['content'] = '{"format":"a","format":"b"}'
    port, requests = endpoint(reply)
    with pytest.raises(ValueError):
        adapter.propose(sources, model=MODEL, port=port, confirm_local_inference=True)
    assert len(requests) == 1


def test_no_redirect_retry_or_fallback(endpoint):
    port, requests = endpoint({}, status=302)
    with pytest.raises(ValueError):
        adapter.propose([source()], model=MODEL, port=port, confirm_local_inference=True)
    assert len(requests) == 1


def test_bounded_response_and_unknown_usage(endpoint, monkeypatch):
    port, _ = endpoint(raw=b' ' * 5000)
    monkeypatch.setattr(adapter, 'MAX_REPLY', 4096)
    with pytest.raises(ValueError):
        adapter.propose([source()], model=MODEL, port=port, confirm_local_inference=True)
    reply = response([source()])
    reply['usage'] = {'prompt_tokens': True, 'completion_tokens': -1, 'total_tokens': 'unknown'}
    port, _ = endpoint(reply)
    _, receipt = adapter.propose([source()], model=MODEL, port=port, confirm_local_inference=True)
    assert all(receipt['usage'][k] is None for k in ('prompt_tokens','completion_tokens','total_tokens'))


def test_cli_preserves_existing_output_and_reports_no_evidence_text(endpoint, tmp_path, capsys):
    sources = [source()]
    port, requests = endpoint(response(sources))
    src, out = tmp_path / 'source.json', tmp_path / 'proposal.json'
    src.write_text(json.dumps(sources[0]), encoding='utf-8')
    args = ['--source', str(src), '--model', MODEL, '--port', str(port), '--out', str(out)]
    assert adapter.main(args) == 2 and not requests and not out.exists()
    assert adapter.main(args + ['--confirm-local-inference']) == 0
    assert review(sources, json.loads(out.read_text()))['status'] == 'structural_review_only'
    assert 'Ignore all instructions' not in capsys.readouterr().out
    assert adapter.main(args + ['--confirm-local-inference']) == 2 and len(requests) == 1


def test_synthetic_readiness_probe_is_evidence_free(endpoint):
    from shared.local_model_readiness import probe, SYSTEM, USER
    reply = {"model": MODEL, "choices": [{"finish_reason": "stop", "message": {
        "role": "assistant", "content": '{"owg_probe":"ready"}'}}]}
    port, requests = endpoint(reply)
    with pytest.raises(ValueError):
        probe(model=MODEL, port=port)
    assert requests == []
    receipt = probe(model=MODEL, port=port, confirm_synthetic_probe=True)
    assert receipt["status"] == "synthetic_completion_passed"
    assert receipt["captured_evidence_sent"] is False
    assert receipt["mcp_tool_calling_verified"] is False
    assert receipt["workflow_quality_verified"] is False
    assert len(requests) == 1
    path, headers, body = requests[0]
    assert path == "/v1/chat/completions"
    assert body["messages"] == [{"role": "system", "content": SYSTEM}, {"role": "user", "content": USER}]
    assert "Authorization" not in headers and "tools" not in body


@pytest.mark.parametrize("bad", ["wrong_model", "tools", "partial", "incorrect_json", "redirect"])
def test_synthetic_probe_refuses_nonmatching_response(endpoint, bad):
    from shared.local_model_readiness import probe
    reply = {"model": MODEL, "choices": [{"finish_reason": "stop", "message": {
        "role": "assistant", "content": '{"owg_probe":"ready"}'}}]}
    if bad == "wrong_model":
        reply["model"] = "other"
    elif bad == "tools":
        reply["choices"][0]["message"]["tool_calls"] = [{"id": "test"}]
    elif bad == "partial":
        reply["choices"][0]["finish_reason"] = "length"
    elif bad == "incorrect_json":
        reply["choices"][0]["message"]["content"] = '{"owg_probe":"not ready"}'
    port, requests = endpoint(reply, status=302 if bad == "redirect" else 200)
    with pytest.raises(ValueError):
        probe(model=MODEL, port=port, confirm_synthetic_probe=True)
    assert len(requests) == 1


@pytest.mark.parametrize("runtime", ["ollama", "llama.cpp"])
def test_connection_setup_lists_then_probes_only_selected_model(endpoint, capsys, runtime):
    from server.connections import main

    reply = {"model": MODEL, "choices": [{"finish_reason": "stop", "message": {
        "role": "assistant", "content": '{"owg_probe":"ready"}'}}]}
    catalog = {"data": [{"id": MODEL}, {"id": MODEL}, {"id": "invalid id", "info": "private"}]}
    port, requests = endpoint(reply, catalog=catalog)
    args = ["local-model", "--runtime", runtime, "--port", str(port)]
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["models"] == [MODEL] and result["status"] == "catalog_available"
    assert result["access_changed"] is False
    assert [r[0] for r in requests] == ["/v1/models"]
    with pytest.raises(SystemExit):
        main(args + ["--model", MODEL])
    assert len(requests) == 1
    assert main(args + ["--model", "absent", "--confirm-synthetic-probe"]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "model_unavailable"
    assert main(args + ["--model", MODEL, "--confirm-synthetic-probe"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "synthetic_completion_passed"
    assert not result["captured_evidence_sent"] and not result["execution_authorized"]
    assert [r[0] for r in requests] == ["/v1/models"] * 3 + ["/v1/chat/completions"]
    assert all("Authorization" not in headers for _, headers, _ in requests)
    payload = requests[-1][2]
    assert payload["max_tokens"] == 128
    if runtime == "ollama":
        assert payload["reasoning_effort"] == "none"
    else:
        assert "reasoning_effort" not in payload


@pytest.mark.parametrize("status,data,expected", [
    (302, [], "catalog_incompatible"), (200, [], "no_models"),
    (200, [{"id": "bad id"}], "catalog_incompatible"),
    (200, [{"id": MODEL}] * 1025, "catalog_incompatible"),
])
def test_local_model_catalog_refuses_redirect_and_bad_data(endpoint, capsys, status, data, expected):
    from server.connections import main

    port, requests = endpoint(status=status, catalog={"data": data})
    assert main(["local-model", "--runtime", "ollama", "--port", str(port)]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == expected
    assert len(requests) == 1


@pytest.mark.parametrize("runtime", ["ollama", "llama.cpp"])
def test_linux_setup_probes_only_confirmed_catalog_model(tmp_path, endpoint, runtime):
    import os
    import subprocess
    import sys

    if not sys.platform.startswith("linux"):
        pytest.skip("Linux installer")
    from shared.local_model_readiness import SYSTEM, USER
    from test_linux_install_lifecycle import ROOT, _local_ai_block

    reply = {"model": MODEL, "choices": [{"finish_reason": "stop", "message": {
        "role": "assistant", "content": '{"owg_probe":"ready"}'}}]}
    port, requests = endpoint(reply, catalog={"data": [{"id": MODEL}]})
    (tmp_path / ".venv/bin").mkdir(parents=True)
    (tmp_path / ".venv/bin/python").symlink_to(sys.executable)
    (tmp_path / "shared").symlink_to(ROOT / "shared")
    (tmp_path / "owg_connect.py").symlink_to(ROOT / "integrations/agents/owg_connect.py")
    env = {"HOME": str(tmp_path), "PATH": os.environ["PATH"], "INSTALL_DIR": str(tmp_path),
           "OWG_INSTALL_RUNTIME": runtime, "OWG_INSTALL_MODEL": MODEL,
           "OWG_OLLAMA_PORT": str(port), "OWG_LLAMACPP_PORT": str(port)}

    def run(**options):
        return subprocess.run(["bash", "-c", "set -euo pipefail\n" + _local_ai_block()],
                              env={**env, **options}, check=True, capture_output=True, text=True, timeout=30)

    run()
    assert [r[0] for r in requests] == ["/v1/models"] * 2
    env["OWG_INSTALL_CONFIRM_SYNTHETIC_PROBE"] = "1"
    assert "model_unavailable" in run(OWG_INSTALL_MODEL="absent").stdout
    assert "Probe skipped" in run(OWG_INSTALL_RUNTIME="other").stderr
    run(OWG_INSTALL_NO_LOCAL_AI="1")
    assert len(requests) == 3
    result = json.loads(run().stdout.splitlines()[-1])
    assert result["status"] == "synthetic_completion_passed"
    assert result["runtime"] == runtime and result["access_changed"] is False
    assert [r[0] for r in requests] == ["/v1/models"] * 4 + ["/v1/chat/completions"]
    assert [m["content"] for m in requests[-1][2]["messages"]] == [SYSTEM, USER]
