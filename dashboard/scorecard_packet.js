/* Human and agent scorecard page. Sends the chosen packet only to the local service. */
(() => {
  'use strict';
  const MAX_BYTES = 2 * 1024 * 1024;
  const ENDPOINT = '/v1/evaluations/human-agent-scorecard';
  const METRICS = [['elapsed_ms', 'Elapsed time (ms)'], ['errors', 'Errors'], ['handoffs', 'Handoffs']];
  const $ = id => document.getElementById(id);
  const el = (tag, text) => { const n = document.createElement(tag); if (text !== undefined) n.textContent = String(text); return n; };
  const shown = value => value === null || value === undefined ? 'unknown' : String(value);
  const session = () => { try { return sessionStorage.getItem('owg_dashboard_session_v1') || ''; } catch (_) { return ''; } };
  let packetText = null, report = null, generation = 0;

  function status(text, error = false) { const s = $('status'); s.textContent = text; s.className = error ? 'error' : ''; }
  function row(cells, header = false) {
    const tr = el('tr');
    cells.forEach((value, i) => { const c = el(i === 0 || header ? 'th' : 'td', value); if (i === 0) c.scope = 'row'; tr.append(c); });
    return tr;
  }
  function clearReport() {
    report = null;
    $('download').disabled = true;
    $('report').hidden = true;
    for (const id of ['arms', 'pairs', 'comparisons', 'limitations']) $(id).replaceChildren();
  }
  function reset() {
    generation += 1; packetText = null;
    $('packet').value = ''; $('score').disabled = true; clearReport(); status('');
  }

  function render(r) {
    const h = r.arms.human, a = r.arms.agent, arms = $('arms');
    arms.replaceChildren(
      row(['Enrolled cases', h.enrolled, a.enrolled]),
      row(['Reviewed runs', h.reviewed_runs, a.reviewed_runs]),
      row(['Missing runs', h.missing_runs, a.missing_runs]),
      row(['Reviewed success', h.outcomes.success, a.outcomes.success]),
      row(['Reviewed failure', h.outcomes.failure, a.outcomes.failure]),
      row(['Outcome unknown', h.outcomes.unknown, a.outcomes.unknown]),
      row(['Consequential errors', h.consequential_errors, a.consequential_errors]),
      row(['Consequential error unknown', h.consequential_error_unknown, a.consequential_error_unknown]),
      row(['Safe successes (success, no consequential error)', h.reviewed_safe_successes, a.reviewed_safe_successes]),
      ...METRICS.map(([key, label]) => row([label + ': median (known)',
        `${shown(h.measurements[key].median)} (${h.measurements[key].known})`,
        `${shown(a.measurements[key].median)} (${a.measurements[key].known})`])));
    $('pairs').replaceChildren(
      row(['Complete pairs', r.complete_pairs]),
      row(['Cases missing at least one arm', r.missing_pair_slots]),
      row(['Human safe, agent not safe or unknown', r.human_safe_agent_not_safe_or_unknown]),
      row(['Agent safe, human not safe or unknown', r.agent_safe_human_not_safe_or_unknown]));
    const blocks = [['All reviewed pairs', r.all_reviewed_pairs], ['Pairs where both arms were a safe success', r.both_reviewed_safe_success_pairs]];
    $('comparisons').replaceChildren(...blocks.map(([title, block]) => {
      const wrap = el('div'); wrap.append(el('h3', `${title} (${block.pairs})`));
      const table = el('table'), head = el('thead'), body = el('tbody');
      head.append(row(['Measure', 'Known pairs', 'Unknown pairs', 'Human median', 'Agent median', 'Median agent − human', 'Agent lower', 'Equal', 'Agent higher'], true));
      METRICS.forEach(([key, label]) => { const m = block.metrics[key];
        body.append(row([label, m.known_pairs, m.unknown_pairs, shown(m.human_median), shown(m.agent_median),
          shown(m.median_agent_minus_human), m.agent_lower, m.equal, m.agent_higher])); });
      table.append(head, body); const scroll = el('div'); scroll.className = 'table-wrap'; scroll.append(table); wrap.append(scroll);
      return wrap;
    }));
    $('limitations').replaceChildren(...r.limitations.map(text => el('li', text)));
    $('report').hidden = false;
  }

  async function score() {
    clearReport();
    if (!['localhost', '127.0.0.1', '[::1]'].includes(location.hostname)) {
      status('Open this page on the local loopback dashboard to score a packet.', true);
      return;
    }
    const token = session();
    if (!token) { status('Local dashboard session missing. Open this page from the OpenWorkGraph dashboard.', true); return; }
    const turn = ++generation; $('score').disabled = true; status('Scoring…');
    try {
      const response = await fetch(ENDPOINT, { method: 'POST', credentials: 'same-origin', cache: 'no-store', redirect: 'error',
        headers: { Authorization: 'OWG-Session ' + token, 'Content-Type': 'application/json' }, body: packetText });
      let value = {}; try { value = await response.json(); } catch (_) {}
      if (turn !== generation) return;
      if (!response.ok) { status(typeof value.detail === 'string' ? value.detail : `Scoring failed (HTTP ${response.status}).`, true); return; }
      report = value; render(value); $('download').disabled = false;
      status(`Scored ${value.enrolled_cases} enrolled cases. Descriptive only; not a ranking or deployment decision.`);
    } catch (_) {
      if (turn === generation) status('Could not reach the local OpenWorkGraph service.', true);
    } finally { if (turn === generation) $('score').disabled = packetText === null; }
  }

  function download() {
    if (!report) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2) + '\n'], { type: 'application/json' }));
    const a = el('a'); a.href = url; a.download = 'owg-human-agent-scorecard.json'; document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 0);
  }

  function choose() {
    const file = $('packet').files && $('packet').files[0], turn = ++generation;
    packetText = null; $('score').disabled = true; clearReport();
    if (!file) { status(''); return; }
    if (file.size > MAX_BYTES) { status('Packet is larger than 2 MiB.', true); return; }
    file.text().then(text => {
      if (turn !== generation) return;
      packetText = text; $('score').disabled = false; status('Packet loaded. Nothing has been sent yet.');
    }, () => { if (turn === generation) status('Could not read the file.', true); });
  }

  window.addEventListener('pagehide', reset);
  document.addEventListener('DOMContentLoaded', () => {
    $('packet').addEventListener('change', choose);
    $('score').addEventListener('click', score);
    $('download').addEventListener('click', download);
    $('clear').addEventListener('click', reset);
    if ($('packet').files.length) choose();  // chosen before this script ran
  });
})();
