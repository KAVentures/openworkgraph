"""Runs setting_change_child.py in its own process.

Importing server.enterprise_app adds its recording filter to the shared server for good, which would drop other tests' events.
"""
import subprocess
import sys
from pathlib import Path


def test_settings_an_ai_app_may_and_may_not_change():
    child = Path(__file__).with_name("setting_change_child.py")
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(child)],
                          cwd=child.parents[1], capture_output=True, text=True, timeout=300)
    assert done.returncode == 0 and "12 passed" in done.stdout, done.stdout[-4000:] + done.stderr[-2000:]
