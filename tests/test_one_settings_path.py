"""Every component finds config.json by the same rule.

The settings file holds the never-record lists, full screen capture and the AI
context level. When WORKFLOW_OBSERVER_CONFIG names a file, the dashboard (which
saves), the server and browser routes, the launcher and the recorder (which
read) must all use that one file; otherwise a never-record entry saved in the
dashboard is silently not enforced by the recorder. With the variable unset,
the file stays next to the installation, as before.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Each reader's idea of where config.json is. Command-line defaults are read
# without running the command: parse_args is stopped and reports the default.
_PATHS = r'''
import argparse, importlib, json, sys
from pathlib import Path

class _Default(Exception):
    pass

def _cli_default(module_name):
    module = importlib.import_module(module_name)
    original = argparse.ArgumentParser.parse_args
    def stop(self, *a, **k):
        raise _Default(self.get_default("config"))
    argparse.ArgumentParser.parse_args = stop
    sys.argv = [module_name]
    try:
        module.main()
    except _Default as found:
        return str(Path(found.args[0]).absolute())
    finally:
        argparse.ArgumentParser.parse_args = original
    raise SystemExit(module_name + " did not parse arguments")

from server import main, presentation, ai_context, capture_exclusions
sys.path.insert(0, str(Path("apps/desktop").absolute()))
import start as launcher
paths = {
    "server": str(main.CONFIG_PATH),
    "presentation": str(presentation._config_path()),
    "ai_context": str(ai_context.config_path()),
    "never_record": str(capture_exclusions._config_path()),
    "launcher": str(launcher.CONFIG),
}
for name in ("collector.main", "collector.secure_main", "collector.secure_worker",
             "connector.sync", "connector.enroll", "connector.control"):
    paths[name] = _cli_default(name)
'''


def _run(code: str, tmp_path: Path, *, config: Path | None, cwd: Path = ROOT) -> str:
    env = os.environ.copy()
    env.update({"WORKFLOW_OBSERVER_DATA": str(tmp_path / "data"), "WORKFLOW_OBSERVER_AUTH_DIR": str(tmp_path / "auth"),
                "PYTHONPATH": str(ROOT)})
    env.pop("WORKFLOW_OBSERVER_CONFIG", None)
    if config is not None:
        env["WORKFLOW_OBSERVER_CONFIG"] = str(config)
    result = subprocess.run([sys.executable, "-c", code], cwd=cwd, env=env, text=True, capture_output=True, timeout=180)
    assert result.returncode == 0, f"stdout={result.stdout}\nstderr={result.stderr}"
    return result.stdout.strip().splitlines()[-1]


def test_every_reader_uses_the_settings_file_named_by_the_environment(tmp_path):
    config = tmp_path / "settings" / "config.json"
    paths = json.loads(_run(_PATHS + "print(json.dumps(paths))", tmp_path, config=config))
    wrong = {name: path for name, path in paths.items() if path != str(config)}
    assert not wrong, f"these readers ignore WORKFLOW_OBSERVER_CONFIG={config}: {wrong}"


def test_never_record_and_ai_level_saved_in_the_dashboard_reach_the_recorder(tmp_path):
    config = tmp_path / "settings" / "config.json"
    config.parent.mkdir()
    config.write_text(json.dumps({"device_id": "keep-me"}), encoding="utf-8")
    # The paths are checked first, so a regression fails before anything is
    # written outside this test's folder.
    out = _run(_PATHS + r'''
assert len(set(paths.values())) == 1, paths
capture_exclusions.update({"apps": ["Signal"], "hosts": ["mybank.example"]})
ai_context.save_user_settings(always_redact=["Project Falcon"])
from collector.main import load_config
recorder = load_config(Path(paths["collector.secure_main"]))
browser = main._runtime_config()
print(json.dumps({"recorder_apps": recorder["excluded_apps"], "browser_hosts": browser["excluded_browser_host_patterns"],
                  "ai": ai_context.user_settings()["always_redact"], "device": recorder.get("device_id")}))
''', tmp_path, config=config)
    seen = json.loads(out)
    assert seen == {"recorder_apps": ["Signal"], "browser_hosts": ["mybank.example"], "ai": ["Project Falcon"],
                    "device": "keep-me"}
    saved = json.loads(config.read_text(encoding="utf-8"))
    assert saved["excluded_apps"] == ["Signal"] and saved["ai_context"]["always_redact"] == ["Project Falcon"]


def test_without_the_variable_the_settings_file_stays_next_to_the_installation(tmp_path):
    paths = json.loads(_run(_PATHS + "print(json.dumps(paths))", tmp_path, config=None))
    expected = str(ROOT / "config.json")
    # The organization connector commands keep their documented default: a
    # config.json in the folder they are run from (here, the installation).
    assert paths == {name: expected for name in paths}, paths
