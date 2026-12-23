from __future__ import annotations

import itertools

import pytest

from server import mcp_http_control as control


class _Process:
    def __init__(self, exits: bool):
        self.code, self.terminated = (1 if exits else None), False

    def poll(self):
        return self.code

    def terminate(self):
        self.terminated, self.code = True, -15

    def wait(self, timeout=None):
        return self.code


@pytest.fixture
def launches(monkeypatch, tmp_path):
    """Fake processes and a fake clock; ``ready_at`` is when a live server answers."""
    clock, started = itertools.count(), []
    state = {"exits": [], "ready_at": 0, "now": 0}

    def now():
        state["now"] = next(clock)
        return state["now"]

    def launch(*_args, **_kwargs):
        started.append(_Process(state["exits"].pop(0) if state["exits"] else False))
        return started[-1]

    monkeypatch.setattr(control.time, "monotonic", now)
    monkeypatch.setattr(control.time, "sleep", lambda _s: None)
    monkeypatch.setattr(control.subprocess, "Popen", launch)
    monkeypatch.setattr(control, "auth_dir", lambda: tmp_path)
    monkeypatch.setattr(control, "_port_free", lambda _port: True)
    monkeypatch.setattr(control, "_verify_instance", lambda *_a: state["now"] >= state["ready_at"])
    for name in ("_PROCESS", "_ENDPOINT", "_INSTANCE_NONCE", "_TOKEN"):
        monkeypatch.setattr(control, name, None)
    return started, state


def test_a_server_that_loads_slowly_is_not_killed(launches):
    started, state = launches
    state["ready_at"] = 20
    assert control.start_http_mcp()["running"] is True
    assert len(started) == 1 and not started[0].terminated


def test_a_server_that_exits_is_replaced_on_another_port(launches):
    started, state = launches
    state["exits"] = [True, False]
    result = control.start_http_mcp()
    assert result["running"] is True and not result["endpoint"].endswith(":8788/mcp")
    assert len(started) == 2


def test_a_server_that_never_answers_is_stopped_once_the_time_is_up(launches):
    started, state = launches
    state["ready_at"] = 10_000
    assert control.start_http_mcp()["running"] is False
    assert len(started) == 1 and started[0].terminated
