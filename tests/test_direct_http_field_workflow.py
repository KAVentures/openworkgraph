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


def test_exported_cli_compares_verified_reviews_and_detects_candidate_drift(project):
    first=command(project,'suggest_http_fields.py',*field_args(project))
    assert first.returncode==0,first.stderr
    first_pin=json.loads((project/'review.json').read_text())['review_sha256']
    changed=json.loads((project/'cases.json').read_text())
    changed['cases'][0]['input']['version']=-1
    (project/'cases-after.json').write_text(json.dumps(changed))
    after_args=list(field_args(project,output='review-after.json'))
    after_args[after_args.index('--cases')+1]='cases-after.json'
    second=command(project,'suggest_http_fields.py',*after_args)
    assert second.returncode==0,second.stderr
    second_pin=json.loads((project/'review-after.json').read_text())['review_sha256']
    operation_pin=(project/'pin.txt').read_text()
    args=[]
    for side,cases,report,pin in (('before','cases.json','review.json',first_pin),
                                  ('after','cases-after.json','review-after.json',second_pin)):
        args.extend(['--'+side+'-spec','spec.json','--'+side+'-cases',cases,
                     '--'+side+'-operations','operations.json','--'+side+'-operations-sha256',operation_pin,
                     '--'+side+'-selection','selection.json','--'+side+'-field-review',report,
                     '--'+side+'-field-review-sha256',pin])
    args+=['--choices','choices.json','--output','comparison.json','--confirm-local-comparison']
    compared=command(project,'compare_http_field_reviews.py',*args)
    assert compared.returncode==0,compared.stderr
    result=json.loads((project/'comparison.json').read_text())
    assert result['case_population']['exact_input_multiset_overlap']==0
    status={(row['activity_id'],row['argument']):row['status'] for row in result['choices']}
    assert status[('resolve','expected_version')]=='path_no_longer_full_support'
    assert result['execution_authorized'] is False and result['business_tools_called'] is False
    assert 'SYNTHETIC_PRIVATE_RECORD' not in json.dumps(result)
    decisions={'activities':{'resolve':{'action':'defer'},'readback':{'action':'carry'}}}
    (project/'decisions.json').write_text(json.dumps(decisions))
    reconcile_args=args[:args.index('--choices')]+['--previous-choices','choices.json',
        '--comparison','comparison.json','--comparison-sha256',result['comparison_sha256'],
        '--decisions','decisions.json','--output','reconciled.json','--confirm-disabled-reconciliation']
    reconciled=command(project,'reconcile_http_field_reviews.py',*reconcile_args)
    assert reconciled.returncode==0,reconciled.stderr
    proposal=json.loads((project/'reconciled.json').read_text())
    assert proposal['enabled'] is False and [b['activity_id'] for b in proposal['bindings']]==['readback']
    assert proposal['proposal_metadata']['field_review_reconciliation']['execution_authorized'] is False
    assert 'SYNTHETIC_PRIVATE_RECORD' not in json.dumps(proposal)
    rehearsal=command(project,'rehearse_http.py','--spec','spec.json','--cases','cases-after.json',
        '--bindings','reconciled.json','--operations','operations.json','--operations-sha256',operation_pin,
        '--output','rehearsal.json','--confirm-local-case-review')
    assert rehearsal.returncode==1,rehearsal.stderr
    blocked=json.loads((project/'rehearsal.json').read_text())
    assert blocked['execution_authorized'] is False and blocked['business_tools_called'] is False
    assert blocked['requirement_route_counts']['customer_bindings_disabled']==1
    assert blocked['requirement_route_counts']['missing_authorized_tool_binding']==1
    assert blocked['requirement_route_counts']['missing_unique_source_record_mapping']==1
    assert 'SYNTHETIC_PRIVATE_RECORD' not in json.dumps(blocked)
    bad_decisions={'activities':{'resolve':{'action':'carry'},'readback':{'action':'carry'}}}
    (project/'decisions.json').write_text(json.dumps(bad_decisions))
    reconcile_args[reconcile_args.index('--output')+1]='refused-reconciliation.json'
    refused=command(project,'reconcile_http_field_reviews.py',*reconcile_args)
    assert refused.returncode!=0 and not (project/'refused-reconciliation.json').exists()
    original=(project/'comparison.json').read_bytes()
    assert command(project,'compare_http_field_reviews.py',*args).returncode!=0
    assert (project/'comparison.json').read_bytes()==original
    args[args.index('--output')+1]='stale.json'
    changed['cases'][0]['input']['issue']='changed-after-review'
    (project/'cases-after.json').write_text(json.dumps(changed))
    refused=command(project,'compare_http_field_reviews.py',*args)
    assert refused.returncode!=0 and not (project/'stale.json').exists()
    assert 'changed-after-review' not in refused.stderr+refused.stdout


def test_exported_openapi_cli_requires_explicit_optional_omission_review(project):
    build = r'''
import json
from pathlib import Path
from test_import_openapi import fixture, PATH
source=fixture()
source['paths'][PATH]['get']['parameters'][0]['required']=False
Path('optional-api.json').write_text(json.dumps(source))
Path('optional-selection.json').write_text(json.dumps({'operations':[{'path':PATH,'method':'get','omit_optional':True}]}))
'''
    prepared=subprocess.run([sys.executable,'-c',build],cwd=project,text=True,capture_output=True,timeout=20)
    assert prepared.returncode==0,prepared.stderr
    proposal=command(project,'import_openapi.py','propose','--openapi','optional-api.json',
        '--origin','https://customer.example','--spec','spec.json','--selection','optional-selection.json',
        '--out','optional-proposal.json')
    assert proposal.returncode==0,proposal.stderr
    packet=json.loads((project/'optional-proposal.json').read_text())
    assert packet['optional_omissions'][0]['fields']==[{'location':'query','name':'verbose'}]
    approval=['approve','--openapi','optional-api.json','--spec','spec.json',
        '--proposal','optional-proposal.json','--proposal-sha256',packet['proposal_sha256'],
        '--review-operation','read_case','--confirm-provider-contracts','--out','optional-approved.json']
    refused=command(project,'import_openapi.py',*approval)
    assert refused.returncode!=0 and not (project/'optional-approved.json').exists()
    approved=command(project,'import_openapi.py',*approval,'--confirm-optional-omissions')
    assert approved.returncode==0,approved.stderr
    catalog=json.loads((project/'optional-approved.json').read_text())
    assert catalog['reviewed'] is True and catalog['allow_writes'] is False
    assert catalog['operations'][0]['query']=={}


def test_exported_openapi_cli_requires_separate_optional_inclusion_and_omission_review(project):
    build = r'''
import json
from pathlib import Path
from test_import_openapi import fixture, PATH
source=fixture();get=source['paths'][PATH]['get']
get['parameters'][0]['required']=False
get['parameters'].append({'name':'page','in':'query','required':False,'schema':{'type':'integer'}})
Path('optional-select-api.json').write_text(json.dumps(source))
Path('optional-select.json').write_text(json.dumps({'operations':[{'path':PATH,'method':'get','omit_optional':True,
    'optional_fields':[{'location':'query','name':'verbose'}]}]}))
'''
    prepared=subprocess.run([sys.executable,'-c',build],cwd=project,text=True,capture_output=True,timeout=20)
    assert prepared.returncode==0,prepared.stderr
    proposed=command(project,'import_openapi.py','propose','--openapi','optional-select-api.json',
        '--origin','https://customer.example','--spec','spec.json','--selection','optional-select.json',
        '--out','optional-select-proposal.json')
    assert proposed.returncode==0,proposed.stderr
    packet=json.loads((project/'optional-select-proposal.json').read_text())
    assert packet['optional_inclusions'][0]['fields']==[{'location':'query','name':'verbose'}]
    assert packet['optional_omissions'][0]['fields']==[{'location':'query','name':'page'}]
    approval=['approve','--openapi','optional-select-api.json','--spec','spec.json',
        '--proposal','optional-select-proposal.json','--proposal-sha256',packet['proposal_sha256'],
        '--review-operation','read_case','--confirm-provider-contracts','--out','optional-select-approved.json']
    for flags in ([],['--confirm-optional-inclusions'],['--confirm-optional-omissions']):
        refused=command(project,'import_openapi.py',*approval,*flags)
        assert refused.returncode!=0 and not (project/'optional-select-approved.json').exists()
    approved=command(project,'import_openapi.py',*approval,'--confirm-optional-inclusions','--confirm-optional-omissions')
    assert approved.returncode==0,approved.stderr
    operation=json.loads((project/'optional-select-approved.json').read_text())['operations'][0]
    assert operation['query']=={'query_verbose':'verbose'}
    assert operation['fields']=={'case_id':'string','query_verbose':'boolean'}
    suite=json.loads((project/'cases.json').read_text());suite['cases'][0]['input']['verbose']=True
    (project/'cases-with-optional.json').write_text(json.dumps(suite))
    (project/'optional-field-selection.json').write_text(json.dumps({'assignments':{'readback':'read_case'}}))
    review=command(project,'suggest_http_fields.py','--spec','spec.json','--cases','cases-with-optional.json',
        '--operations','optional-select-approved.json','--operations-sha256',approved.stdout.strip(),
        '--selection','optional-field-selection.json','--output','optional-field-review.json','--confirm-local-field-review')
    assert review.returncode==0,review.stderr
    fields=json.loads((project/'optional-field-review.json').read_text())
    arguments={row['argument']:row for row in fields['selected_activities'][0]['arguments']}
    assert '/verbose' in arguments['query_verbose']['full_support_paths']
    choices={'argument_choices':{'readback':{'case_id':'/issue','query_verbose':'/verbose'}}}
    (project/'optional-choices.json').write_text(json.dumps(choices))
    proposed=command(project,'propose_http_bindings.py','--spec','spec.json','--cases','cases-with-optional.json',
        '--operations','optional-select-approved.json','--operations-sha256',approved.stdout.strip(),
        '--selection','optional-field-selection.json','--field-review','optional-field-review.json',
        '--field-review-sha256',fields['review_sha256'],'--choices','optional-choices.json',
        '--output','optional-binding.json','--confirm-disabled-proposal')
    assert proposed.returncode==0,proposed.stderr
    binding=json.loads((project/'optional-binding.json').read_text())
    assert binding['enabled'] is False and binding['bindings'][0]['argument_map']['query_verbose']=='/verbose'
    assert binding['proposal_metadata']['business_tools_called'] is False
