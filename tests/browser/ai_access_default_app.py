"""Owned loopback dashboard as a fresh install leaves it: AI access untouched (OFF)."""
import os
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
scratch=Path(os.environ['OWG_BROWSER_TEST_DIR'])
os.environ.update(WORKFLOW_OBSERVER_DATA=str(scratch/'data'),
    WORKFLOW_OBSERVER_AUTH_DIR=str(scratch/'auth'),WORKFLOW_OBSERVER_CONFIG=str(scratch/'config.json'))
import importlib  # noqa: E402
import re  # noqa: E402
from server.secure_app import app  # noqa: E402,F401
# Compose the same dashboard and route modules as the shipped runner, read from its
# source so this harness cannot drift from production; background workers stay off.
_runner=(ROOT/'server'/'enterprise_runner.py').read_text(encoding='utf-8')
for _module in re.findall(r'^\s+import (server\.\w+)(?:\s+as\s+\w+)?\s*(?:#.*)?$',_runner,re.M):
    importlib.import_module(_module)
from server.local_auth import create_dashboard_session, ensure_api_token  # noqa: E402

(scratch/'session.txt').write_text(create_dashboard_session(),encoding='utf-8')
# The local AI bearer, so the test can act as a connected agent from Node (never from the page).
(scratch/'token.txt').write_text(ensure_api_token(),encoding='utf-8')

# Route only this disposable test process to the synthetic model server.
if os.environ.get("OWG_TEST_MODEL_PORT"):
    from shared.local_model_readiness import PORTS
    PORTS["ollama"] = int(os.environ["OWG_TEST_MODEL_PORT"])
