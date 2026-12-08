"""Deterministic cancellation regression for a pre-query interrupt."""
import threading
import time

import pytest

from server.event_log_execution import ExecutionControl, ExecutionStopped


@pytest.mark.parametrize('reason', ['cancelled', 'timed_out'])
def test_interrupt_is_retried_if_first_interrupt_precedes_native_execution(reason):
    entered = threading.Event()
    allow_execution = threading.Event()
    running = threading.Event()
    interrupted = threading.Event()
    errors = []

    class NativeConnection:
        def __init__(self):
            self.calls = 0

        def execute(self, sql):
            entered.set()
            assert allow_execution.wait(3)
            running.set()
            if not interrupted.wait(3):
                raise RuntimeError('native execution was not interrupted')
            raise RuntimeError('native driver interrupted')

        def interrupt(self):
            self.calls += 1
            if running.is_set():
                interrupted.set()

    conn = NativeConnection()
    control = ExecutionControl(time.monotonic() + 10)

    def run():
        try:
            with control.connection(conn) as owned:
                owned.execute('SELECT 1')
        except Exception as exc:
            errors.append(exc)

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    try:
        assert entered.wait(3)
        control.stop(reason)
        assert not interrupted.is_set()  # The first native interrupt was lost.
    finally:
        allow_execution.set()
    worker.join(4)
    assert not worker.is_alive()
    assert interrupted.is_set()
    assert conn.calls >= 2
    assert len(errors) == 1 and isinstance(errors[0], ExecutionStopped)
    assert errors[0].reason == reason
    calls_after_detach = conn.calls
    time.sleep(0.07)
    assert conn.calls == calls_after_detach
