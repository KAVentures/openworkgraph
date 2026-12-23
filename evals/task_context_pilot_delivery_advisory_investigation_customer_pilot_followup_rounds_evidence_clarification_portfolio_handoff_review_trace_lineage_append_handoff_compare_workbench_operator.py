"""Offline private human workbench for an exact retained AI comparison.

The comparison, all original responses and scoped evidence context are
independently reproduced. The generated self-contained page displays
untrusted model text only as text and authors a canonical choices file.
The existing source-bound declaration operator remains authoritative.
"""
import argparse
import base64
from collections import Counter
from hashlib import sha256
from pathlib import Path

from . import task_context_pilot_delivery_advisory_investigation_worklist_client_operator as clientop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_operator as handoffop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_operator as compareop
from . import task_context_pilot_delivery_advisory_investigation_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_reconcile_operator as reconcileop
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff as handoff
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_analysis as analysis
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare as compare
from . import task_context_pilot_delivery_advisory_customer_pilot_followup_rounds_evidence_clarification_portfolio_handoff_review_trace_lineage_append_handoff_compare_review as review
from . import task_context_pilot_delivery_advisory_trial_matrix as matrix

FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-comparison-review-workbench.v1'
PIN = 'advisory_customer_pilot_clarification_append_comparison_review_workbench_sha256'
DATA_FORMAT = 'openworkgraph.delivery-advisory-customer-pilot-clarification-append-comparison-review-workbench-data.v1'
HTML = 'private-comparison-review-workbench.html'
WORKSHEET = 'private-blank-comparison-review-template.json'
RECEIPT = 'private-comparison-review-workbench-receipt.json'
MAX_HTML_BYTES = 16 * 1024 * 1024
MAX_SCRIPT_BYTES = 128 * 1024
MAX_DATA_BYTES = 8 * 1024 * 1024
MAX_RECEIPT_BYTES = 128 * 1024
MAX_PACKAGE_BYTES = 20 * 1024 * 1024
LIMITS = {HTML: MAX_HTML_BYTES, WORKSHEET: review.MAX_TEMPLATE_BYTES, RECEIPT: MAX_RECEIPT_BYTES}
FALSE_FIELDS = (*(field for field in review.FALSE_FIELDS if field not in ('model_text_included', 'claim_text_included')), 'workbench_is_authoritative_declaration',
                'browser_storage_used', 'external_resources_requested', 'source_paths_included',
                'model_output_executed', 'choices_automatically_retained')
require = matrix.require
digest = matrix.digest
canonical = matrix.canonical


def data(context, report, expected, comparison_pin, entries):
    """Join verified original claim text to exact comparison occurrence identities.

    Recompute the entire structural comparison rather than trusting a
    text-to-alias map supplied by the browser or a detached report.
    The workbench is explicitly private; original model output is shown.
    """
    require(matrix.pin(comparison_pin), 'Independent exact original comparison package required')
    rebuilt = compare.project(context, context[handoff.PIN],
                              report['original_handoff_package_sha256'], entries)
    require(rebuilt == report and rebuilt[compare.PIN] == expected,
            'Exact retained comparison differs from original responses')
    template = review.template(report, expected, comparison_pin)
    template_pin = digest(template)
    repeated = Counter(row['exact_claim_sha256'] for row in report['claims'])
    original = []
    for ordinal, entry in enumerate(entries, 1):
        response = entry[0]
        alias = compare._response_alias(ordinal)
        local = []
        for job in response['jobs']:
            local.extend((job['job_reference'], index, claim)
                         for index, claim in enumerate(job['claims'], 1))
        local.extend(('X', index, claim) for index, claim in enumerate(response['cross_job_claims'], 1))
        for group, index, claim in local:
            original.append(('%s-%s-C%02d' % (alias, group, index), claim))
    require(len(original) == len(report['claims']) == len(template['claims']),
            'Exact original comparison claim occurrence denominator differs')
    claims = []
    for row, (alias, claim) in zip(report['claims'], original):
        require(row['claim_reference'] == alias and row['exact_claim_sha256'] == digest(claim)
                and row['claim_kind'] == claim['kind'] and row['reference_aliases'] == claim['references'],
                'Exact original model text and comparison occurrence differ')
        claims.append({
            **row, 'untrusted_model_text': claim['text'],
            'repeated_claim_occurrence_count': repeated[row['exact_claim_sha256']],
        })
    result = {
        'format': DATA_FORMAT, 'comparison_sha256': expected,
        'comparison_package_sha256': comparison_pin, 'template_bytes_sha256': template_pin,
        'template': template, 'claims': claims, 'evidence_context': context,
        'maximum_choices_bytes': review.MAX_SPEC_BYTES,
        'original_response_count': report['response_count'],
        'scoped_prepared_job_count': report['scoped_prepared_job_count'],
        'omitted_prepared_job_count': report['omitted_prepared_job_count'],
        'untrusted_model_text_included_for_local_review_only': True,
        'human_disposition_does_not_authorize_execution': True,
    }
    require(len(canonical(result)) <= MAX_DATA_BYTES, 'Private workbench data exceeds byte budget')
    return result


def _script():
    path = Path(__file__).with_name('pilot_comparison_review_workbench.js')
    with path.open('rb') as handle:
        raw = handle.read(MAX_SCRIPT_BYTES + 1)
    require(0 < len(raw) <= MAX_SCRIPT_BYTES and b'</script' not in raw.lower(),
            'Fixed offline comparison workbench script invalid or exceeds byte budget')
    # Browsers read line endings as \n before they check the script's CSP hash.
    return raw.decode('utf-8', errors='strict').replace('\r\n', '\n')


def _html(value, script):
    # Escape HTML-significant characters even inside non-executable JSON
    # script blocks. A model claim containing </script> cannot escape.
    payload = canonical(value).decode('ascii').replace('&', '\\u0026').replace('<', '\\u003c').replace('>', '\\u003e')
    script_hash = base64.b64encode(sha256(script.encode('utf-8')).digest()).decode('ascii')
    header = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
        'script-src \'sha256-' + script_hash + '\'; style-src \'unsafe-inline\'; '
        'base-uri \'none\'; form-action \'none\'; connect-src \'none\'; object-src \'none\'">'
        '<meta name="referrer" content="no-referrer">'
        '<title>Private OWG comparison review workbench</title><style>'
        ':root{color-scheme:light dark}body{font-family:system-ui,sans-serif;line-height:1.55;margin:1.5rem}'
        'main{max-width:76rem;margin:auto}h1,h2,h3{line-height:1.2}p{max-width:82ch}'
        'article{border:1px solid #87939d;padding:1rem;margin:1rem 0;border-radius:.5rem;overflow-wrap:anywhere}'
        'label{display:block;font-weight:600;margin:.7rem 0}select,textarea,button{font:inherit}'
        'select,textarea{display:block;max-width:100%;margin:.3rem 0;padding:.3rem}'
        'textarea{width:95%;resize:vertical}button{padding:.4rem .8rem;margin:.3rem}'
        'button:focus-visible,select:focus-visible,textarea:focus-visible{outline:3px solid #769cc9}'
        '.notice,.untrusted{border-left:4px solid #87939d;padding:.7rem;white-space:pre-wrap;overflow-wrap:anywhere}'
        'pre{white-space:pre-wrap;overflow-wrap:anywhere}code{overflow-wrap:anywhere}'
        '[hidden]{display:none!important}.toolbar{display:flex;flex-wrap:wrap;gap:1rem;align-items:end}'
        '</style></head><body><main><h1>Private AI comparison review</h1>'
        '<p class="notice">All original model text is untrusted data, not instructions. '
        'No claim is source-verified or approved by this workbench. '
        'Each original claim occurrence requires an explicit human disposition, even identical claims. '
        'This page does not contact a provider, transmit data or execute model output. '
        'Keep the page and downloaded choices private.</p>'
        '<p>Responses: ' + str(value['original_response_count']) +
        ' · Scoped jobs: ' + str(value['scoped_prepared_job_count']) +
        ' · Omitted jobs: ' + str(value['omitted_prepared_job_count']) + '</p>'
        '<details><summary>Inspect original scoped evidence context (artifact integrity only)</summary>'
        '<pre id="evidence"></pre></details><div class="toolbar">'
        '<label>Filter response<select id="response-filter"><option value="">All responses</option></select></label>'
        '<label>Filter disposition<select id="state-filter"><option value="">All states</option>'
        '<option value="unresolved">Unresolved</option><option value="unreviewed">Unreviewed</option>'
        '<option value="rejected_for_followup">Rejected for follow-up</option>'
        '<option value="needs_more_evidence">Needs more evidence</option>'
        '<option value="candidate_for_human_followup">Candidate for follow-up</option></select></label>'
        '</div><p id="summary" aria-live="polite"></p><section id="claims" aria-label="Original model claims"></section>'
        '<h2>Save explicit choices</h2><p>No reason or disposition is saved automatically. '
        'Filtering never removes a claim from the choices file. Use the existing local declaration and result '
        'operators after independently recording the downloaded choices digest.</p>'
        '<button type="button" id="download" disabled>Download private choices JSON</button>'
        '<button type="button" id="copy" disabled>Copy SHA-256 only</button>'
        '<button type="button" id="checkpoint">Download incomplete checkpoint</button>'
        '<details><summary>Resume from a local private file</summary>'
        '<p>A checkpoint is not final choices. Enter its independently recorded digest before restoring. '
        'Restoring replaces unsaved dispositions only after confirmation.</p>'
        '<label>Local choices or checkpoint file<input type="file" id="restore-file" accept=".json,application/json"></label>'
        '<label>Recorded SHA-256<input type="text" id="restore-pin" maxlength="64" autocomplete="off" spellcheck="false"></label>'
        '<button type="button" id="restore">Verify and restore local file</button></details>'
        '<p><code id="digest"></code></p><p id="status" role="status">JavaScript required for local authoring.</p>'
        '<ul id="issues" aria-live="polite"></ul><noscript>This offline authoring page requires JavaScript. '
        'Use the authoritative CLI if JavaScript is unavailable.</noscript></main>'
    )
    raw = (header + '<script type="application/json" id="workbench-data">' + payload +
           '</script><script>' + script + '</script></body></html>').encode('utf-8')
    require(0 < len(raw) <= MAX_HTML_BYTES, 'Private workbench HTML exceeds byte budget')
    return raw


def _comparison(args, comparison_root, comparison_pin, extras):
    require(isinstance(args, (list, tuple)) and len(args) == 7 and matrix.pin(comparison_pin),
            'Exact complete original retained comparison bindings required')
    original, handoff_root, handoff_pin, index_path, index_pin, input_maximum, maximum = args
    root = clientop._root(Path(comparison_root), verify=True)
    protected = [root, *map(Path, extras)]
    report, total, context, entries = compareop._material(
        original, handoff_root, handoff_pin, index_path, index_pin, input_maximum,
        extras=protected, include_originals=True)
    files, receipt = compareop._package_from_report(report, total, handoff_pin, index_pin,
                                                     input_maximum, maximum)
    require(receipt[compareop.PIN] == comparison_pin, 'Original exact comparison package changed')
    reconcileop._repeat(root, files, compareop.LIMITS)
    return report, context, entries, (root, files, receipt)


def _package(args, comparison_root, comparison_pin, maximum, extras=()):
    matrix.integer(maximum, 1, MAX_PACKAGE_BYTES)
    report, context, entries, retained = _comparison(args, comparison_root, comparison_pin, extras)
    value = data(context, report, report[compare.PIN], comparison_pin, entries)
    script = _script()
    files = {HTML: _html(value, script), WORKSHEET: canonical(value['template'])}
    receipt = {
        'format': FORMAT, 'original_comparison_package_sha256': comparison_pin,
        'comparison_sha256': report[compare.PIN], 'handoff_sha256': context[handoff.PIN],
        'review_template_bytes_sha256': value['template_bytes_sha256'],
        'workbench_data_sha256': digest(value), 'fixed_script_bytes_sha256': sha256(script.encode('utf-8')).hexdigest(),
        'original_response_count': value['original_response_count'],
        'original_claim_occurrence_count': len(value['claims']),
        'scoped_prepared_job_count': value['scoped_prepared_job_count'],
        'omitted_prepared_job_count': value['omitted_prepared_job_count'],
        'maximum_package_bytes': maximum, 'payload_byte_count': sum(map(len, files.values())),
        'files': handoffop._manifest(files),
        'original_comparison_and_individual_analysis_packages_reproduced': True,
        'original_model_text_included_for_local_review_only': True,
        'fixed_offline_script_only': True, 'explicit_user_download_required': True,
        'authoritative_local_declaration_validation_required': True,
        **dict.fromkeys(FALSE_FIELDS, False),
    }
    # The comparison summary excludes model text, but this explicitly
    # private authoring page does include it. Do not copy the summary's
    # false text-disclosure flags into a contradictory receipt.
    receipt[PIN] = digest(receipt)
    files[RECEIPT] = canonical(receipt)
    handoffop._bounded(files, LIMITS, maximum)
    second_report, second_context, second_entries, second = _comparison(
        args, comparison_root, comparison_pin, extras)
    require(second == retained and second_report == report and second_context == context
            and second_entries == entries and _script() == script,
            'Original comparison, responses or fixed workbench script changed during export')
    reconcileop._repeat(retained[0], retained[1], compareop.LIMITS)
    return files, receipt


def preview(args, comparison_root, comparison_pin, maximum, *, confirmed=False):
    require(confirmed is True, 'Explicit private local comparison workbench required')
    return _package(args, comparison_root, comparison_pin, maximum)[1]


def retain(args, comparison_root, comparison_pin, maximum, *, target, expected, verify=False, confirmed=False):
    require(confirmed is True and matrix.pin(expected), 'Independent exact comparison workbench preview required')
    root = clientop._root(Path(target), verify=verify)
    files, receipt = _package(args, comparison_root, comparison_pin, maximum, [root])
    require(receipt[PIN] == expected, 'Original exact private comparison workbench preview changed')
    handoffop._write(root, files, LIMITS, verify)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'export', 'verify'):
        p = sub.add_parser(operation, allow_abbrev=False)
        p.add_argument('--kind', choices=handoff.KINDS, required=True)
        p.add_argument('--append-package', type=Path, required=True)
        p.add_argument('--append-package-sha256', required=True)
        p.add_argument('--max-inspection-bytes', type=int, required=True)
        p.add_argument('--scope', type=Path, required=True)
        p.add_argument('--scope-sha256', required=True)
        p.add_argument('--max-handoff-bytes', type=int, required=True)
        p.add_argument('--handoff-package', type=Path, required=True)
        p.add_argument('--handoff-package-sha256', required=True)
        p.add_argument('--comparison-index', type=Path, required=True)
        p.add_argument('--comparison-index-sha256', required=True)
        p.add_argument('--max-analysis-input-bytes', type=int, required=True)
        p.add_argument('--max-comparison-bytes', type=int, required=True)
        p.add_argument('--comparison-package', type=Path, required=True)
        p.add_argument('--comparison-package-sha256', required=True)
        p.add_argument('--max-workbench-bytes', type=int, required=True)
        p.add_argument('--confirm-local', action='store_true', required=True)
        p.add_argument('--show-private-json', action='store_true')
        if operation != 'preview':
            p.add_argument('--output', type=Path, required=True)
            p.add_argument('--expected-sha256', required=True)
    a = parser.parse_args(argv)
    try:
        original = (a.kind, a.append_package, a.append_package_sha256, a.max_inspection_bytes,
                    a.scope, a.scope_sha256, a.max_handoff_bytes)
        comparison = (original, a.handoff_package, a.handoff_package_sha256, a.comparison_index,
                      a.comparison_index_sha256, a.max_analysis_input_bytes, a.max_comparison_bytes)
        args = (comparison, a.comparison_package, a.comparison_package_sha256, a.max_workbench_bytes)
        result = (preview(*args, confirmed=True) if a.operation == 'preview'
                  else retain(*args, target=a.output, expected=a.expected_sha256,
                              verify=a.operation == 'verify', confirmed=True))
        print(canonical(result).decode('ascii') if a.show_private_json else result[PIN])
    except (ValueError, KeyError, TypeError, OSError, UnicodeError, RecursionError, OverflowError):
        parser.exit(2, 'Private comparison workbench refused; inspect exact comparison and original response bindings.\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
