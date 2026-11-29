"""Exercise the actual exported HTTP field-review and binding-proposal commands."""
from __future__ import annotations

from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import pytest

from shared.process_agent_project import build_runtime_project
from test_process_agent_project import packet


@pytest.fixture
def project(tmp_path):
    with ZipFile(BytesIO(build_runtime_project(packet()))) as archive:
        archive.extractall(tmp_path)
    # Generate controlled reviewed inputs using the exported project's own
    # synthetic fixture and contract, never a provider or customer data.
    code = r'''
import json
from pathlib import Path
from copy import deepcopy
from execute import digest
from test_execute_http import documents
spec,plan,case,bindings,_,catalog,_=documents()
suite={"format":"openworkgraph.reviewed-shadow-cases.v1",
       "process_reference":bindings["process_reference"],"spec_sha256":digest(spec),
       "reviewed_by_customer":True,"case_inputs_authorized":True,
       "cases":[{"id":"case_1","category":"normal","input":deepcopy(case),
                 "expected":{"status":"proposal","accepted_routes":[plan["activity_ids"]],"review_confirmed":True}}]}
selection={"assignments":{"resolve":"resolve_case","readback":"read_case"}}
choices={"argument_choices":{"resolve":{"issue":"/issue","expected_version":"/version","request_id":"/request_id"},
                             "readback":{"issue":"/issue"}}}
for name,value in (("spec.json",spec),("cases.json",suite),("operations.json",catalog),
                   ("selection.json",selection),("choices.json",choices)):
    Path(name).write_text(json.dumps(value),encoding="utf-8")
Path("pin.txt").write_text(digest(catalog),encoding="utf-8")
'''
    created = subprocess.run([sys.executable, '-c', code], cwd=tmp_path, text=True,
                             capture_output=True, timeout=20)
    assert created.returncode == 0, created.stderr
    # A process-wide transport trap proves the CLI path itself stays offline.
    (tmp_path / 'sitecustomize.py').write_text(
        'import socket\ndef blocked(*args, **kwargs):\n    raise AssertionError("network prohibited")\nsocket.socket.connect = blocked\n',
        encoding='utf-8')
    return tmp_path


def command(project: Path, script: str, *arguments: str):
    env={**os.environ, 'PYTHONPATH':str(project), 'PYTHONDONTWRITEBYTECODE':'1'}
    return subprocess.run([sys.executable, script, *arguments], cwd=project, env=env,
                          text=True, capture_output=True, timeout=30)


def field_args(project: Path, output='review.json'):
    return ('--spec','spec.json','--cases','cases.json','--operations','operations.json',
            '--operations-sha256',(project/'pin.txt').read_text(), '--selection','selection.json',
            '--output',output,'--confirm-local-field-review')


def proposal_args(project: Path, review_pin: str, output='proposal.json'):
    return ('--spec','spec.json','--cases','cases.json','--operations','operations.json',
            '--operations-sha256',(project/'pin.txt').read_text(), '--selection','selection.json',
            '--field-review','review.json','--field-review-sha256',review_pin,
            '--choices','choices.json','--output',output,'--confirm-disabled-proposal')


def test_exported_cli_review_to_disabled_proposal_stays_offline(project):
    reviewed=command(project,'suggest_http_fields.py',*field_args(project))
    assert reviewed.returncode==0, reviewed.stderr
    review=json.loads((project/'review.json').read_text())
    assert review['review_sha256']==json.loads(reviewed.stdout)['review_sha256']
    assert review['business_tools_called'] is False and review['execution_authorized'] is False
    proposed=command(project,'propose_http_bindings.py',*proposal_args(project,review['review_sha256']))
    assert proposed.returncode==0, proposed.stderr
    result=json.loads((project/'proposal.json').read_text())
    assert result['enabled'] is False and len(result['bindings'])==2
    assert all(item['authorized'] is False and item['operation_kind']=='unmapped' for item in result['bindings'])
    assert result['proposal_metadata']['business_tools_called'] is False
    for private in ('SYNTHETIC_PRIVATE_RECORD','synthetic-idempotency-key'):
        assert private not in json.dumps(review) and private not in json.dumps(result)
        assert private not in reviewed.stdout+reviewed.stderr+proposed.stdout+proposed.stderr


def test_cli_refuses_stale_inputs_and_existing_outputs_without_overwrite(project):
    assert command(project,'suggest_http_fields.py',*field_args(project)).returncode==0
    original=(project/'review.json').read_bytes()
    repeated=command(project,'suggest_http_fields.py',*field_args(project))
    assert repeated.returncode!=0 and (project/'review.json').read_bytes()==original
    pin=json.loads(original)['review_sha256']
    cases=json.loads((project/'cases.json').read_text())
    cases['cases'][0]['input']['issue']='changed'
    (project/'cases.json').write_text(json.dumps(cases))
    refused=command(project,'propose_http_bindings.py',*proposal_args(project,pin))
    assert refused.returncode!=0 and not (project/'proposal.json').exists()
    assert 'changed' not in refused.stdout+refused.stderr


def test_cli_requires_confirmation_and_rejects_ambiguous_json(project):
    args=field_args(project)
    denied=command(project,'suggest_http_fields.py',*args[:-1])
    assert denied.returncode!=0 and not (project/'review.json').exists()
    (project/'selection.json').write_text('{"assignments":{},"assignments":{}}')
    denied=command(project,'suggest_http_fields.py',*args)
    assert denied.returncode!=0 and not (project/'review.json').exists()
