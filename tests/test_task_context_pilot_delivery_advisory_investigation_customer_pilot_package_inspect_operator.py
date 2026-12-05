"""Inspect retained customer packages without original source access."""
from hashlib import sha256
import json

import pytest

from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_operator as package
from evals import task_context_pilot_delivery_advisory_investigation_customer_pilot_package_inspect_operator as inspector
from test_task_context_pilot_delivery_advisory_investigation_customer_pilot_package_operator import retain


def make(tmp_path, full=True):
    args, sources = retain(tmp_path, full)
    receipt = package.preview(*args, confirmed=True)
    root = tmp_path / 'package'
    package.export(*args, root, receipt[package.PIN], confirmed=True)
    return root, receipt, args, sources


@pytest.mark.parametrize('full', [False, True])
def test_retained_inspection_without_original_declarations(tmp_path, full):
    root, receipt, args, sources = make(tmp_path, full)
    args[0].unlink()
    from pathlib import Path
    for item in sources.values():
        if item is not None:
            Path(item['path']).unlink()
    result = inspector.inspect(root, receipt[package.PIN], confirmed=True)
    assert result['verified_file_count'] == (7 if full else 4)
    assert result['retained_report_identity_links_checked']
    assert result['html_reproduced_from_retained_review']
    assert not result['original_source_bytes_read_in_this_operation']
    assert not result['original_report_arithmetic_fully_recomputed_in_this_operation']
    target = tmp_path / 'inspection.json'
    assert inspector.export(root, receipt[package.PIN], target, result[inspector.PIN], confirmed=True) == result
    assert inspector.verify(root, receipt[package.PIN], target, result[inspector.PIN], confirmed=True) == result


@pytest.mark.parametrize('which', ['receipt', 'html', 'measurement', 'acceptance', 'review', 'ledger', 'joint', 'evidence',
                                   'extra', 'missing', 'wrong_pin', 'symlink'])
def test_tampered_package_refused(tmp_path, which):
    root, receipt, _, _ = make(tmp_path)
    names = {'receipt': package.RECEIPT, 'html': package.HTML, 'measurement': package.MEASUREMENT,
             'acceptance': package.ACCEPTANCE, 'review': package.REVIEW, 'ledger': package.LEDGER,
             'joint': package.JOINT, 'evidence': package.EVIDENCE}
    expected = receipt[package.PIN]
    if which in names:
        path = root / names[which]
        path.write_bytes(path.read_bytes() + b' ')
    elif which == 'extra':
        (root / 'extra').write_text('unexpected')
    elif which == 'missing':
        (root / package.HTML).unlink()
    elif which == 'wrong_pin':
        expected = '0' * 64
    else:
        path = root / package.HTML
        other = tmp_path / 'external.html'
        path.rename(other)
        path.symlink_to(other)
    with pytest.raises((ValueError, OSError)):
        inspector.inspect(root, expected, confirmed=True)


def test_resigned_changed_html_still_refused(tmp_path):
    root, receipt, _, _ = make(tmp_path)
    raw = b'<html>Unexpected HTML</html>'
    (root / package.HTML).write_bytes(raw)
    row = next(row for row in receipt['files'] if row['name'] == package.HTML)
    row.update(byte_count=len(raw), bytes_sha256=sha256(raw).hexdigest())
    receipt[package.PIN] = package.digest({k: v for k, v in receipt.items() if k != package.PIN})
    (root / package.RECEIPT).write_bytes(package.canonical(receipt))
    with pytest.raises(ValueError):
        inspector.inspect(root, receipt[package.PIN], confirmed=True)


def test_resigned_mismatched_review_link_refused(tmp_path):
    root, receipt, _, _ = make(tmp_path)
    value = json.loads((root / package.REVIEW).read_bytes())
    field = inspector.review.PIN
    value['measurement_report_sha256'] = '0' * 64
    value[field] = package.digest({k: v for k, v in value.items() if k != field})
    raw = package.canonical(value)
    (root / package.REVIEW).write_bytes(raw)
    row = next(row for row in receipt['files'] if row['name'] == package.REVIEW)
    row.update(byte_count=len(raw), bytes_sha256=sha256(raw).hexdigest(), logical_sha256=value[field])
    receipt[package.PIN] = package.digest({k: v for k, v in receipt.items() if k != package.PIN})
    (root / package.RECEIPT).write_bytes(package.canonical(receipt))
    with pytest.raises(ValueError):
        inspector.inspect(root, receipt[package.PIN], confirmed=True)
