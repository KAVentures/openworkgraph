"""Fast package inspection checks bytes without claiming fresh source verification."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_pilot_review_package_operator as package
from evals import task_context_pilot_delivery_advisory_investigation_pilot_review_package_inspect_operator as inspect
from evals import task_context_pilot_delivery_advisory_trial_review_manifest as manifest
from evals import task_context_pilot_delivery_advisory_trial_brief as brief
from evals import task_context_pilot_delivery_advisory_trial_brief_render as render
from test_task_context_pilot_delivery_advisory_trial_brief import material, p


def make(tmp_path, disposition=False):
    root = tmp_path / 'package'
    root.mkdir(mode=0o700)
    value = brief.project(*material())
    declared = brief.declaration(value, value[brief.PIN], 'owner') if disposition else None
    if declared is not None:
        declared['arms'][0].update(state='collect_more_evidence', declared_date='2027-01-08',
                                   private_reason='Local private decision')
    declaration_pin = p(declared) if declared is not None else None
    report = brief.disposition(value, value[brief.PIN], declared, declaration_pin) if declared is not None else None
    files = {package.BRIEF: brief.canonical(value),
             package.HTML: render.render(value, value[brief.PIN], declared, declaration_pin)}
    if report is not None:
        files[package.DISPOSITION] = brief.canonical(report)
    identities = {name: {'sha256': p(name), 'digest_kind': 'logical' if name in manifest.LOGICAL else 'canonical_bytes'}
                  if name not in manifest.OPTIONAL_FIELDS else None for name in manifest.FIELDS}
    for name, key in (('specification', 'frozen_specification_sha256'), ('trial_report', 'trial_report_sha256'),
                      ('agreement_report', 'original_agreement_sha256'), ('criteria', 'criteria_specification_bytes_sha256'),
                      ('tariff_roster', 'tariff_roster_bytes_sha256')):
        identities[name]['sha256'] = value[key]
    if declared is not None:
        identities['disposition_declaration'] = {'sha256': declaration_pin, 'digest_kind': 'canonical_bytes'}
    receipt = {'format': package.FORMAT, 'manifest_bytes_sha256': p('manifest'), 'declared_manifest_id': 'pilot',
               'source_identities': identities, 'frozen_specification_sha256': value['frozen_specification_sha256'],
               'trial_report_sha256': value['trial_report_sha256'], 'brief_sha256': value[brief.PIN],
               'disposition_sha256': report[brief.DECISION_PIN] if report else None,
               'files': [{'name': name, 'byte_count': len(raw), 'bytes_sha256': sha256(raw).hexdigest()}
                         for name, raw in files.items()], 'original_retained_sources_reproduced': True,
               **dict.fromkeys(inspect.FALSE_FIELDS, False)}
    receipt[package.PIN] = p(receipt)
    files[package.RECEIPT] = brief.canonical(receipt)
    for name, raw in files.items():
        path = root / name
        path.write_bytes(raw)
        path.chmod(0o600)
    return root, receipt


@pytest.mark.parametrize('disposition', [False, True])
def test_fast_inspection_round_trip_without_original_sources(tmp_path, disposition):
    root, receipt = make(tmp_path, disposition)
    pin = receipt[package.PIN]
    result = inspect.inspect(root, pin, confirmed=True)
    assert result['verified_file_count'] == (3 if disposition else 2)
    assert result['retained_receipt_and_artifact_bytes_verified']
    assert result['receipt_declares_original_source_reproduction']
    assert not result['original_retained_sources_reproduced_in_this_operation']
    assert not result['html_rerendered_in_this_operation']
    assert not result['safe_html_rendering_independently_verified']
    assert not result['receipt_truth_independently_verified']
    target = tmp_path / 'inspection.json'
    assert inspect.export(root, pin, target, result[inspect.PIN], confirmed=True) == result
    assert inspect.verify(root, pin, target, result[inspect.PIN], confirmed=True) == result
    assert str(tmp_path).encode() not in inspect.canonical(result)


@pytest.mark.parametrize('which', ['receipt', 'html', 'brief', 'disposition', 'extra', 'missing', 'wrong_pin', 'symlink'])
def test_tampered_or_incomplete_package_refused(tmp_path, which):
    root, receipt = make(tmp_path, True)
    pin = receipt[package.PIN]
    names = {'receipt': package.RECEIPT, 'html': package.HTML, 'brief': package.BRIEF,
             'disposition': package.DISPOSITION}
    if which in names:
        path = root / names[which]
        path.write_bytes(path.read_bytes() + b' ')
    elif which == 'extra':
        (root / 'extra').write_text('unexpected')
    elif which == 'missing':
        (root / package.HTML).unlink()
    elif which == 'wrong_pin':
        pin = '0' * 64
    else:
        path = root / package.HTML
        other = tmp_path / 'other.html'
        path.rename(other)
        path.symlink_to(other)
    with pytest.raises((ValueError, OSError)):
        inspect.inspect(root, pin, confirmed=True)


@pytest.mark.parametrize('which', ['path', 'digest_kind', 'source', 'file_order', 'authority', 'false_claim', 'disposition'])
def test_resigned_invalid_receipt_contract_refused(tmp_path, which):
    root, receipt = make(tmp_path)
    if which == 'path':
        receipt['source_identities']['criteria']['path'] = '/private/path'
    elif which == 'digest_kind':
        receipt['source_identities']['trial_report']['digest_kind'] = 'canonical_bytes'
    elif which == 'source':
        receipt['source_identities']['trial_report']['sha256'] = '0' * 64
    elif which == 'file_order':
        receipt['files'].reverse()
    elif which == 'authority':
        receipt['deployment_approved'] = True
    elif which == 'false_claim':
        receipt['original_retained_sources_reproduced'] = False
    elif which == 'disposition':
        receipt['disposition_sha256'] = '0' * 64
    receipt[package.PIN] = p({key: value for key, value in receipt.items() if key != package.PIN})
    (root / package.RECEIPT).write_bytes(brief.canonical(receipt))
    with pytest.raises(ValueError):
        inspect.inspect(root, receipt[package.PIN], confirmed=True)


def test_no_source_claim_even_for_independently_pinned_html_with_changed_contents(tmp_path):
    root, receipt = make(tmp_path)
    raw = b'<html>Different retained presentation</html>'
    (root / package.HTML).write_bytes(raw)
    row = receipt['files'][1]
    row.update(byte_count=len(raw), bytes_sha256=sha256(raw).hexdigest())
    receipt[package.PIN] = p({key: value for key, value in receipt.items() if key != package.PIN})
    (root / package.RECEIPT).write_bytes(brief.canonical(receipt))
    result = inspect.inspect(root, receipt[package.PIN], confirmed=True)
    assert result['retained_receipt_and_artifact_bytes_verified']
    assert not result['html_rerendered_in_this_operation']
    assert not result['safe_html_rendering_independently_verified']


def test_exclusive_output_and_confirmation(tmp_path):
    root, receipt = make(tmp_path)
    pin = receipt[package.PIN]
    result = inspect.inspect(root, pin, confirmed=True)
    with pytest.raises(ValueError):
        inspect.inspect(root, pin)
    with pytest.raises(ValueError):
        inspect.export(root, pin, root / 'extra.json', result[inspect.PIN], confirmed=True)
    with pytest.raises(ValueError):
        inspect.export(root, pin, tmp_path / 'wrong.json', '0' * 64, confirmed=True)
