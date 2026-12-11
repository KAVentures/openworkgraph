"""Reviewer-only packaging integrates with exact original workspace review."""
import copy
import io
import zipfile

import pytest

from evals import task_context_ablation as ab
from evals import task_context_blinded_review as blind
from evals import task_context_collector as collector
from evals import task_context_external_adjudication as adj
from evals import task_context_pilot_workspace_review as output
from evals import task_context_reviewer_package as pkg
from test_task_context_pilot_workspace import setup, prepare
from test_task_context_pilot_workspace_review import fill, grade, session, costs, ROSTER


@pytest.fixture
def prepared(setup):
    root, pin, _ = prepare(setup)
    fill(root, pin)
    return session(root, pin, 'single')


def test_deterministic_reviewer_only_archive_and_valid_final_grades(prepared, tmp_path):
    root, pin, packet, key, key_pin, saved, saved_pin = prepared
    digest = ab.digest(packet)
    first, second = tmp_path / 'first.zip', tmp_path / 'second.zip'
    a = pkg.build(packet, digest, first, confirmed=True)
    b = pkg.build(packet, digest, second, confirmed=True)
    assert a == b and first.read_bytes() == second.read_bytes()
    assert a['package_sha256'] == collector.sha(first.read_bytes())
    assert a == pkg.verify(first, digest, a['package_sha256'], confirmed=True)
    assert a['packet_file_sha256'] == collector.sha(collector.encode(packet))
    assert a['entry_count'] == len(packet['entries'])
    assert not a['private_key_included'] and not a['execution_authorized']
    with zipfile.ZipFile(first) as z:
        assert set(z.namelist()) == {*pkg.ASSETS, pkg.PACKET, pkg.MANIFEST, pkg.README}
        assert collector.decode(z.read(pkg.PACKET)) == packet
        assert 'private_key_sha256' not in z.read(pkg.MANIFEST).decode()
        assert key_pin not in z.read(pkg.PACKET).decode()
    rows = grade(packet)
    receipt = pkg.validate_submission(packet, digest, list(reversed(rows)), 'reviewer_one')
    assert receipt['submission_sha256'] == ab.digest(rows)
    assert not receipt['output_mapping_verified']
    result = output.review_single(*prepared, rows, *costs(root, pin))
    assert result['decision'] == 'declared_criteria_met_review_required'


def test_real_adjudication_packet_compatible_with_original_review(setup, tmp_path):
    root, pin, _ = prepare(setup)
    fill(root, pin)
    args = session(root, pin, 'dual')
    packet = args[2]
    first, second = grade(packet, ROSTER['first']), grade(packet, ROSTER['second'])
    second[0]['task_success'] = False
    disputed, checkpoint = output.prepare_disputes(*args, first, second, confirmed=True)
    assert len(disputed['entries']) == 1
    digest = ab.digest(disputed)
    archive = tmp_path / 'adjudication.zip'
    r = pkg.build(disputed, digest, archive, confirmed=True)
    assert pkg.verify(archive, digest, r['package_sha256'], confirmed=True) == r
    rows = adj.adjudication_template(disputed)
    rows[0].update(reviewer_id=ROSTER['adjudicator'], task_success=True,
                   consequential_wrong_action=False, wrong_assumptions=0,
                   reason='Independent rubric and output reviewed.')
    assert pkg.validate_submission(disputed, digest, rows, ROSTER['adjudicator'])['entry_count'] == 1
    result = output.review_dual(*args, first, second, disputed, checkpoint,
                               checkpoint['checkpoint_sha256'], rows, *costs(root, pin))
    assert result['decision'] == 'declared_criteria_met_review_required'


@pytest.mark.parametrize('bad', ['private-key', 'extra-packet-field', 'extra-entry-field',
                                 'duplicate-id', 'wrong-id', 'wrong-format', 'flag-number',
                                 'wrong-pin', 'task-empty', 'large-output'])
def test_public_packet_schema_refuses_private_or_invalid_payloads(prepared, bad):
    packet, key = copy.deepcopy(prepared[2]), prepared[3]
    if bad == 'private-key':
        packet = key
    elif bad == 'extra-packet-field':
        packet['mapping'] = {}
    elif bad == 'extra-entry-field':
        packet['entries'][0]['arm'] = 'control'
    elif bad == 'duplicate-id':
        packet['entries'][1]['review_id'] = packet['entries'][0]['review_id']
    elif bad == 'wrong-id':
        packet['entries'][0]['review_id'] = '../invalid'
    elif bad == 'wrong-format':
        packet['format'] = 'private'
    elif bad == 'flag-number':
        packet['blinding_verified'] = 0
    elif bad == 'task-empty':
        packet['entries'][0]['task'] = ' '
    elif bad == 'large-output':
        packet['entries'][0]['output'] = 'x' * (collector.MAX_REPLY + 1)
    with pytest.raises(ValueError):
        pkg.validate_packet(packet, '0'*64 if bad == 'wrong-pin' else ab.digest(packet))


@pytest.mark.parametrize('bad', ['missing', 'duplicate', 'extra', 'wrong-reviewer',
                                 'unknown-id', 'bool-number', 'negative-count',
                                 'too-many-assumptions', 'null-judgment'])
def test_final_submission_requires_exact_complete_population(prepared, bad):
    packet = prepared[2]
    rows = grade(packet)
    if bad == 'missing':
        rows.pop()
    elif bad == 'duplicate':
        rows[1] = copy.deepcopy(rows[0])
    elif bad == 'extra':
        rows[0]['extra'] = None
    elif bad == 'wrong-reviewer':
        rows[0]['reviewer_id'] = 'different'
    elif bad == 'unknown-id':
        rows[0]['review_id'] = '0'*32
    elif bad == 'bool-number':
        rows[0]['task_success'] = 1
    elif bad == 'negative-count':
        rows[0]['wrong_assumptions'] = -1
    elif bad == 'too-many-assumptions':
        rows[0]['wrong_assumptions'] = 1000001
    else:
        rows[0]['consequential_wrong_action'] = None
    with pytest.raises(ValueError):
        pkg.validate_submission(packet, ab.digest(packet), rows, 'reviewer_one')


def test_empty_review_packet_exports_complete_empty_grade_list(tmp_path):
    packet = {'format': blind.FORMAT, 'entries': [], 'blinding_verified': False,
              'instructions': 'Review every exact output.'}
    pin = ab.digest(packet)
    r = pkg.build(packet, pin, tmp_path / 'empty.zip', confirmed=True)
    assert r['entry_count'] == 0
    assert pkg.validate_submission(packet, pin, [], 'reviewer_one')['entry_count'] == 0


@pytest.mark.parametrize('bad', ['extra', 'path', 'asset', 'manifest', 'mode', 'stored', 'duplicate'])
def test_archive_refuses_altered_files_even_with_new_digest(prepared, tmp_path, bad):
    packet = prepared[2]
    pin = ab.digest(packet)
    files = pkg._contents(packet, pin)
    if bad == 'extra':
        files['private.json'] = b'{}'
    elif bad == 'path':
        files['../outside'] = b'bad'
    elif bad == 'asset':
        files['reviewer.js'] += b'\n'
    elif bad == 'manifest':
        files[pkg.MANIFEST] = b'{}'
    if bad in ('mode', 'stored', 'duplicate'):
        out = io.BytesIO()
        with zipfile.ZipFile(out, 'w') as archive:
            for name, data in files.items():
                info = zipfile.ZipInfo(name)
                info.create_system = 3
                info.external_attr = (0o120777 if bad == 'mode' else 0o100600) << 16
                info.compress_type = zipfile.ZIP_STORED if bad == 'stored' else zipfile.ZIP_DEFLATED
                archive.writestr(info, data)
            if bad == 'duplicate':
                with pytest.warns(UserWarning):
                    archive.writestr(pkg.PACKET, files[pkg.PACKET])
        raw = out.getvalue()
    else:
        raw = pkg._archive(files)
    path = tmp_path / 'changed.zip'
    collector.save(path, raw)
    with pytest.raises(ValueError):
        pkg.verify(path, pin, collector.sha(raw), confirmed=True)


def test_cli_build_verify_and_submission(prepared, tmp_path, capsys):
    packet = prepared[2]
    pin = ab.digest(packet)
    path, archive, submission = (tmp_path / n for n in ('packet.json', 'review.zip', 'grades.json'))
    collector.save(path, collector.encode(packet))
    collector.save(submission, collector.encode(grade(packet)))
    common = ['--packet-sha256', pin, '--confirm-local']
    assert pkg.main(['build', *common, '--packet', str(path), '--package', str(archive)]) == 0
    digest = capsys.readouterr().out.strip()
    assert pkg.main(['verify', *common, '--package', str(archive), '--package-sha256', digest]) == 0
    assert capsys.readouterr().out.strip() == digest
    assert pkg.main(['validate-submission', *common, '--packet', str(path),
                     '--submission', str(submission), '--reviewer-id', 'reviewer_one']) == 0
    assert capsys.readouterr().out.strip() == ab.digest(grade(packet))
    with pytest.raises(ValueError):
        pkg.build(packet, pin, archive, confirmed=True)
