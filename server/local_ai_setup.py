"""One-click local AI setup for the dashboard (Ollama first, llama.cpp connect).

The person starts setup from Connections and confirms every step first. A
setup job then, in order:

1. detects Ollama on IPv4 loopback;
2. runs the platform's official install command only if the person confirmed
   that exact command (on macOS and Windows without Homebrew or winget the
   dashboard opens the official download page instead; nothing runs here);
3. starts ``ollama serve`` when Ollama is installed but not answering, and
   waits for it;
4. pulls the chosen model through Ollama's ``/api/pull`` and keeps streamed
   progress for the dashboard. Cancel closes the stream; Ollama keeps the
   partial download, so starting again resumes it;
5. runs the existing evidence-free local model check;
6. saves the endpoint and model as the local AI configuration.

For llama.cpp, setup only connects a llama-server that is already running.

Setup never changes AI access. That stays a separate switch the person turns
on or off. Every request goes to 127.0.0.1 only. No captured work is sent.
"""
from __future__ import annotations

import http.client
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from shared import local_ai_config
from shared import local_model_readiness as readiness

from .db import DATA_DIR

FORMAT = local_ai_config.FORMAT
RECOMMENDED_MODEL = "qwen3:0.6b"
RECOMMENDED_MODEL_SIZE = "about 520 MB"
# Ollama names: [namespace/]model[:tag]. No registry host, no "..", no spaces.
_PART = r"[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?"
PULL_MODEL = re.compile(rf"{_PART}(?:/{_PART})?(?::[A-Za-z0-9][A-Za-z0-9._-]{{0,63}})?\Z")
PORTS = readiness.PORTS

START_WAIT_SECONDS = 60.0
POLL_SECONDS = 0.5
STALL_TIMEOUT_SECONDS = 120.0
CANCEL_CHECK_SECONDS = 0.25
INSTALL_TIMEOUT_SECONDS = 15 * 60
CHECK_TIMEOUT_SECONDS = 120
MAX_LINE = 64 * 1024

LINUX_SCRIPT = "curl -fsSL https://ollama.com/install.sh | sh"
DOWNLOADS = {"darwin": "https://ollama.com/download/Ollama.dmg",
             "win32": "https://ollama.com/download/OllamaSetup.exe"}
LLAMA_CPP_GUIDE = "https://github.com/ggml-org/llama.cpp#quick-start"

TERMINAL = {"done", "failed", "cancelled"}


class _CancellableSocket(socket.socket):
    """A socket whose reads end soon after ``cancelled`` is set.

    Shutting a socket down wakes a waiting read on POSIX but not on Windows,
    where Cancel would otherwise wait for the stall limit.
    """
    cancelled: threading.Event
    stall_limit: float

    def recv_into(self, *args: Any, **kwargs: Any) -> int:
        deadline = time.monotonic() + self.stall_limit
        while True:
            if self.cancelled.is_set():
                raise ConnectionAbortedError("setup was cancelled")
            try:
                return super().recv_into(*args, **kwargs)
            except TimeoutError:
                if time.monotonic() >= deadline:
                    raise


class SetupBusy(RuntimeError):
    """Another setup job is still running."""


class _Stop(Exception):
    def __init__(self, status: str, message: str, **extra: Any):
        super().__init__(status)
        self.status, self.message, self.extra = status, message, extra


def valid_pull_model(name: Any) -> bool:
    return isinstance(name, str) and ".." not in name and bool(PULL_MODEL.fullmatch(name))


def catalog_id(name: str) -> str:
    """The ID Ollama's OpenAI-compatible list uses: a tag is always present."""
    return name if ":" in name else name + ":latest"


def _config_path() -> Path:
    return DATA_DIR / local_ai_config.FILENAME


def saved_config() -> dict[str, Any] | None:
    return local_ai_config.load(_config_path())


def _save_config(runtime: str, port: int, model: str) -> dict[str, Any]:
    data = {"format": FORMAT, "runtime": runtime, "port": port,
            "base_url": f"http://127.0.0.1:{port}/v1", "model": model,
            "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    path = _config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".owg-local-ai-", suffix=".tmp", dir=path.parent)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        json.dump(data, out)
    if os.name == "posix":
        os.chmod(temp, 0o600)
    os.replace(temp, path)
    return data


def _clean(text: Any, limit: int = 200) -> str:
    return re.sub(r"[\x00-\x1f\x7f]+", " ", str(text or ""))[:limit].strip()


# Detection --------------------------------------------------------------------

def _get_json(port: int, path: str, timeout: float) -> Any:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request("GET", path, headers={"Accept": "application/json"})
        response = conn.getresponse()
        body = response.read(MAX_LINE + 1)
        if response.status != 200 or len(body) > MAX_LINE:
            raise ValueError("unexpected answer")
        return json.loads(body)
    finally:
        conn.close()


def ollama_version(port: int, timeout: float = 2.0) -> str | None:
    try:
        reply = _get_json(port, "/api/version", timeout)
    except (OSError, ValueError, http.client.HTTPException):
        return None
    version = reply.get("version") if isinstance(reply, dict) else None
    return _clean(version, 40) if isinstance(version, str) else None


def ollama_models(port: int, timeout: float = 5.0) -> list[str]:
    try:
        reply = _get_json(port, "/api/tags", timeout)
    except (OSError, ValueError, http.client.HTTPException):
        return []
    items = reply.get("models") if isinstance(reply, dict) else None
    names = [item.get("name") for item in items or [] if isinstance(item, dict)]
    return sorted({name for name in names if isinstance(name, str) and readiness.adapter.MODEL.fullmatch(name)})


def locate_ollama() -> str | None:
    """The ollama executable, or the macOS app bundle path; never launches anything."""
    found = shutil.which("ollama")
    if found:
        return found
    for path in readiness._KNOWN_LOCATIONS["ollama"]:
        if path.endswith(".app"):
            inner = os.path.join(path, "Contents", "Resources", "ollama")
            if os.path.exists(inner):
                return inner
        elif os.path.exists(path):
            return path
    return None


def _privileged_install_possible() -> bool:
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        return True
    if not shutil.which("sudo"):
        return False
    try:
        return subprocess.run(["sudo", "-n", "true"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=5, check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def install_plan(platform: str | None = None) -> dict[str, Any]:
    """The official install route for this computer, shown verbatim before anything runs."""
    platform = platform or sys.platform
    if platform.startswith("linux"):
        # Whether administrator rights are available (sudo without a password)
        # is checked only after the person confirms, never while detecting.
        runnable = bool(shutil.which("curl"))
        return {"method": "official_script", "argv": ["sh", "-c", LINUX_SCRIPT], "command": LINUX_SCRIPT,
                "runnable": runnable, "source": "https://ollama.com/download/linux", "needs_admin": True,
                "note": "The script installs Ollama as a system service and needs administrator rights. "
                        "If OpenWorkGraph cannot get them without a password, run it in a terminal instead."
                if runnable else "Install curl, or run this in a terminal after installing it."}
    if platform == "darwin" and shutil.which("brew"):
        argv = ["brew", "install", "ollama"]
        return {"method": "brew", "argv": argv, "command": " ".join(argv), "runnable": True,
                "source": "https://formulae.brew.sh/formula/ollama", "note": None}
    if platform == "win32" and shutil.which("winget"):
        argv = ["winget", "install", "--id", "Ollama.Ollama", "--exact", "--source", "winget",
                "--accept-package-agreements", "--accept-source-agreements"]
        return {"method": "winget", "argv": argv, "command": " ".join(argv), "runnable": True,
                "source": "https://winget.run/pkg/Ollama/Ollama", "note": None}
    url = DOWNLOADS.get(platform)
    if url:
        return {"method": "download", "argv": None, "command": None, "runnable": False, "url": url,
                "source": "https://ollama.com/download",
                "note": "Open the official installer, run it, then start setup again."}
    return {"method": "unsupported", "argv": None, "command": None, "runnable": False,
            "source": "https://ollama.com/download", "note": "Install Ollama from ollama.com, then start setup again."}


def detect(runtime: str, port: int | None = None) -> dict[str, Any]:
    port = PORTS[runtime] if port is None else port
    if runtime == "llama.cpp":
        catalog = readiness.check(runtime=runtime, port=port, timeout=3)
        return {"runtime": runtime, "port": port, "running": catalog["status"] in {"catalog_available", "no_models"},
                "catalog_status": catalog["status"], "models": catalog.get("models", []),
                "installed": catalog.get("runtime_found"), "install": None, "guide": LLAMA_CPP_GUIDE}
    version = ollama_version(port)
    installed = version is not None or locate_ollama() is not None
    # The install route (and its sudo probe) is only worked out when it is needed.
    plan = None if installed else {key: value for key, value in install_plan().items() if key != "argv"}
    return {"runtime": runtime, "port": port, "running": version is not None, "version": version,
            "installed": installed, "models": ollama_models(port) if version else [], "install": plan}


# Setup job --------------------------------------------------------------------

class SetupJob:
    def __init__(self, *, runtime: str, port: int, model: str, install_command: str | None):
        self.id = uuid.uuid4().hex
        self.runtime, self.port, self.model, self.install_command = runtime, port, model, install_command
        self.cancel_event = threading.Event()
        self._lock = threading.Lock()
        self._conn: http.client.HTTPConnection | None = None
        self._process: subprocess.Popen | None = None
        self._layers: dict[str, tuple[int, int]] = {}
        self.state: dict[str, Any] = {
            "id": self.id, "runtime": runtime, "port": port, "model": model, "phase": "detecting",
            "status": "running", "message": "", "steps": [], "progress": None, "install_log": [],
            "check": None, "saved": None, "ai_access_changed": False,
            "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return json.loads(json.dumps(self.state))

    def _update(self, **values: Any) -> None:
        with self._lock:
            self.state.update(values)

    def _step(self, name: str, outcome: str) -> None:
        with self._lock:
            self.state["steps"].append({"step": name, "outcome": outcome})

    def cancel(self) -> None:
        self.cancel_event.set()
        with self._lock:
            conn = self._conn
        if conn is not None and conn.sock is not None:
            try:
                conn.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def _cancelled(self) -> None:
        if self.cancel_event.is_set():
            raise _Stop("cancelled", "Setup cancelled. Start it again to resume where it stopped.")

    # Steps ----------------------------------------------------------------

    def run(self) -> None:
        try:
            if self.runtime == "ollama":
                self._run_ollama()
            else:
                self._run_llama_cpp()
            self._update(phase="done", status="done", message="Local AI is set up. AI access was not changed.")
        except _Stop as stop:
            if self.cancel_event.is_set() and stop.status != "cancelled":
                stop = _Stop("cancelled", "Setup cancelled. Start it again to resume where it stopped.")
            self._update(status="cancelled" if stop.status == "cancelled" else "failed",
                         failure=stop.status, message=stop.message, **stop.extra)
        except Exception:  # noqa: BLE001 - a job must always end in a terminal state
            self._update(status="failed", failure="unexpected", message="Setup stopped unexpectedly. Try again.")

    def _run_ollama(self) -> None:
        self._cancelled()
        version = ollama_version(self.port)
        if version is None:
            executable = locate_ollama()
            if executable is None:
                self._install()
                executable = locate_ollama()
            self._start(executable)
        else:
            self._step("detect", "running")
        self._cancelled()
        target = catalog_id(self.model)
        if target in ollama_models(self.port):
            self._step("pull", "already_present")
        else:
            self._pull()
        self._check(target)

    def _run_llama_cpp(self) -> None:
        self._cancelled()
        catalog = readiness.check(runtime="llama.cpp", port=self.port, timeout=3)
        if catalog["status"] not in {"catalog_available", "no_models"}:
            raise _Stop("not_running", "llama-server is not answering on port %d. Start it with a model "
                        "(for example: llama-server -hf ggml-org/Qwen3-0.6B-GGUF --port %d), then try again."
                        % (self.port, self.port), guide=LLAMA_CPP_GUIDE)
        self._step("detect", "running")
        self._check(self.model)

    def _install(self) -> None:
        plan = install_plan()
        if not plan["runnable"] or self.install_command is None or self.install_command != plan["command"]:
            raise _Stop("not_installed", "Ollama is not installed on this computer.",
                        install={key: value for key, value in plan.items() if key != "argv"})
        if plan.get("needs_admin") and not _privileged_install_possible():
            raise _Stop("install_needs_terminal", "Installing Ollama needs administrator rights. Run this in a "
                        "terminal (it asks for your password), then set up again: " + plan["command"],
                        install={key: value for key, value in plan.items() if key != "argv"})
        self._update(phase="installing", message="Installing Ollama: " + plan["command"])
        # A silent installer (or one that writes without newlines) must not
        # block the deadline or cancellation on a pipe read. Spool output in
        # a private temporary directory and independently read its bounded tail.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
            output = Path(directory) / "installer.log"

            def refresh_log() -> None:
                with output.open("rb") as reader:
                    reader.seek(max(0, output.stat().st_size - 32768))
                    raw_lines = reader.read(32768).splitlines()
                lines = [_clean(raw.decode("utf-8", "replace"), 300) for raw in raw_lines]
                self._update(install_log=[line for line in lines if line][-20:])

            try:
                with output.open("wb") as writer:
                    process = subprocess.Popen(plan["argv"], stdin=subprocess.DEVNULL, stdout=writer,
                                               stderr=subprocess.STDOUT, start_new_session=os.name != "nt")
            except OSError:
                raise _Stop("install_failed", "Could not run the installer. Install Ollama from ollama.com.") from None
            with self._lock:
                self._process = process
            deadline = time.monotonic() + INSTALL_TIMEOUT_SECONDS
            try:
                while process.poll() is None:
                    self._cancelled()
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise _Stop("install_failed", "The Ollama installer timed out. See its last lines below.")
                    refresh_log()
                    self.cancel_event.wait(min(0.2, remaining))
                self._cancelled()
                code = process.returncode
            finally:
                try:
                    if process.poll() is None:
                        # Stop the private installer process group on POSIX;
                        # on Windows the directly launched process is stopped.
                        try:
                            if os.name == "nt":
                                process.kill()
                            else:
                                os.killpg(process.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        process.wait(timeout=5)
                    refresh_log()
                finally:
                    with self._lock:
                        self._process = None
        if code != 0:
            raise _Stop("install_failed", "The Ollama installer did not finish. See its last lines below.")
        self._step("install", plan["method"])

    def _start(self, executable: str | None) -> None:
        if executable is None:
            raise _Stop("start_failed", "Ollama was installed but OpenWorkGraph cannot find it. "
                        "Start the Ollama app, then try again.")
        self._update(phase="starting", message="Starting Ollama…")
        if ollama_version(self.port) is None:
            try:
                spawn_server(executable, self.port)
            except OSError:
                raise _Stop("start_failed", "Could not start Ollama. Start the Ollama app, then try again.") from None
        deadline = time.monotonic() + START_WAIT_SECONDS
        while time.monotonic() < deadline:
            self._cancelled()
            if ollama_version(self.port, timeout=1.0) is not None:
                self._step("start", "running")
                return
            time.sleep(POLL_SECONDS)
        raise _Stop("start_failed", "Ollama did not start within %d seconds. Start the Ollama app, then try again."
                    % START_WAIT_SECONDS)

    def _progress(self, message: dict[str, Any]) -> None:
        digest, total, completed = message.get("digest"), message.get("total"), message.get("completed")
        if isinstance(digest, str) and type(total) is int and total > 0:
            done = completed if type(completed) is int and 0 <= completed <= total else 0
            self._layers[digest[:80]] = (done, total)
        totals = sum(total for _, total in self._layers.values())
        dones = sum(done for done, _ in self._layers.values())
        self._update(progress={"status": _clean(message.get("status"), 80), "completed": dones, "total": totals})

    def _pull(self) -> None:
        self._update(phase="pulling", message="Downloading %s…" % self.model,
                     progress={"status": "starting", "completed": 0, "total": 0})
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=STALL_TIMEOUT_SECONDS)
        with self._lock:
            self._conn = conn
        try:
            self._cancelled()
            body = json.dumps({"model": self.model, "stream": True}).encode("utf-8")
            conn.request("POST", "/api/pull", body=body,
                         headers={"Content-Type": "application/json", "Accept": "application/x-ndjson"})
            plain = conn.sock
            conn.sock = _CancellableSocket(plain.family, plain.type, plain.proto, fileno=plain.detach())
            conn.sock.cancelled, conn.sock.stall_limit = self.cancel_event, STALL_TIMEOUT_SECONDS
            conn.sock.settimeout(CANCEL_CHECK_SECONDS)
            response = conn.getresponse()
            if response.status != 200:
                raw = response.read(MAX_LINE)
                try:
                    error = json.loads(raw).get("error")
                except (ValueError, AttributeError):
                    error = None
                raise _Stop("pull_failed", "Ollama could not download %s: %s" % (
                    self.model, _clean(error) or "HTTP %d" % response.status))
            while True:
                self._cancelled()
                line = response.readline(MAX_LINE + 1)
                if not line:
                    break
                if len(line) > MAX_LINE:
                    raise _Stop("pull_failed", "Ollama sent an unexpected answer while downloading.")
                if not line.strip():
                    continue
                try:
                    message = json.loads(line)
                except ValueError:
                    raise _Stop("pull_failed", "Ollama sent an unexpected answer while downloading.") from None
                if not isinstance(message, dict):
                    continue
                if message.get("error"):
                    raise _Stop("pull_failed", "Ollama could not download %s: %s" % (
                        self.model, _clean(message["error"])))
                self._progress(message)
                if message.get("status") == "success":
                    self._step("pull", "downloaded")
                    return
        except TimeoutError:
            self._cancelled()
            raise _Stop("pull_interrupted", "The download stalled. Start setup again to resume it.") from None
        except (OSError, http.client.HTTPException):
            self._cancelled()
            raise _Stop("pull_interrupted", "The download was interrupted. Start setup again to resume it.") from None
        finally:
            with self._lock:
                self._conn = None
            conn.close()
        self._cancelled()
        raise _Stop("pull_interrupted", "The download was interrupted. Start setup again to resume it.")

    def _check(self, model: str) -> None:
        self._update(phase="checking", message="Sending a synthetic test to %s…" % model)
        result = readiness.check(runtime=self.runtime, port=self.port, model=model,
                                 confirm_synthetic_probe=True, timeout=CHECK_TIMEOUT_SECONDS)
        self._update(check={key: result.get(key) for key in ("status", "elapsed_ms", "model")})
        self._cancelled()
        if result["status"] != "synthetic_completion_passed":
            raise _Stop("check_failed", "The model did not pass the synthetic test (%s). Nothing was saved."
                        % result["status"])
        self._step("check", "passed")
        self._update(phase="saving")
        self._update(saved=_save_config(self.runtime, self.port, model))
        self._step("save", "saved")


def spawn_server(executable: str, port: int) -> None:
    """Start ``ollama serve`` on loopback, detached, with output in a local log."""
    env = dict(os.environ, OLLAMA_HOST=f"127.0.0.1:{port}")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(DATA_DIR / "ollama-serve.log", "ab") as log:
        kwargs: dict[str, Any] = {"stdin": subprocess.DEVNULL, "stdout": log, "stderr": subprocess.STDOUT, "env": env}
        if os.name == "nt":
            kwargs["creationflags"] = (subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
                                       | getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            kwargs["start_new_session"] = True
        subprocess.Popen([executable, "serve"], **kwargs)


_JOB_LOCK = threading.Lock()
_JOB: SetupJob | None = None


def _run_in_background(job: SetupJob) -> None:
    threading.Thread(target=job.run, name="owg-local-ai-setup", daemon=True).start()


_runner: Callable[[SetupJob], None] = _run_in_background


def start(*, runtime: str, port: int | None, model: str, install_command: str | None = None) -> dict[str, Any]:
    global _JOB
    if runtime not in PORTS:
        raise ValueError("unsupported runtime")
    if runtime == "ollama" and not valid_pull_model(model):
        raise ValueError("invalid model name")
    if runtime == "llama.cpp" and not (isinstance(model, str) and readiness.adapter.MODEL.fullmatch(model)):
        raise ValueError("invalid model identifier")
    if runtime == "llama.cpp" and install_command is not None:
        raise ValueError("llama.cpp is never installed by setup")
    port = PORTS[runtime] if port is None else port
    with _JOB_LOCK:
        if _JOB is not None and _JOB.snapshot()["status"] == "running":
            raise SetupBusy("setup is already running")
        _JOB = SetupJob(runtime=runtime, port=port, model=model, install_command=install_command)
        job = _JOB
    _runner(job)
    return job.snapshot()


def current() -> dict[str, Any] | None:
    with _JOB_LOCK:
        job = _JOB
    return job.snapshot() if job else None


def cancel() -> dict[str, Any] | None:
    with _JOB_LOCK:
        job = _JOB
    if job is None:
        return None
    job.cancel()
    return job.snapshot()


def reset_for_tests() -> None:
    global _JOB
    with _JOB_LOCK:
        job, _JOB = _JOB, None
    if job is not None:
        job.cancel()
