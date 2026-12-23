/* Local viewer for aggregate output from evals.human_agent_scorecard. */
(() => {
  'use strict';
  const metrics = [['elapsed_ms','Elapsed time (ms)'],['errors','Errors'],['handoffs','Handoffs']];
  function requireValid(ok) {
    if (!ok) throw new Error('Invalid scorecard');
  }
  function count(n, max) {
    requireValid(Number.isInteger(n) && n >= 0 && n <= max);
    return n;
  }
  function measure(value, known, delta=false) {
    if (!known) {
      requireValid(value === null);
      return 'Unknown';
    }
    requireValid(Number.isFinite(value) && Math.abs(value) <= Number.MAX_SAFE_INTEGER &&
      (delta || value >= 0) && Number.isInteger(value * 2));
    return value;
  }
  function element(tag, text) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function table(title, headings, rows) {
    const wrap = element('div');
    wrap.style.overflowX = 'auto';
    const grid = element('table');
    grid.append(element('caption', title));
    const head = grid.createTHead().insertRow();
    for (const label of headings) {
      const cell = element('th', label);
      cell.scope = 'col';
      head.append(cell);
    }
    const body = grid.createTBody();
    for (const values of rows) {
      const row = body.insertRow();
      const label = element('th', values[0]);
      label.scope = 'row';
      row.append(label);
      for (const value of values.slice(1)) row.insertCell().textContent = value;
    }
    wrap.append(grid);
    return wrap;
  }
  function render(report) {
    requireValid(report.format === 'owg.human-agent-scorecard.v1' &&
      report.status === 'descriptive_reviewed_records_only' && report.deployment_authorized === false);
    const n = count(report.enrolled_cases,1000);
    const paired = count(report.complete_pairs,n);
    const safe = count(report.both_reviewed_safe_success_pairs.pairs,paired);
    requireValid(n > 0 && report.missing_pair_slots === n-paired);
    const {human,agent} = report.arms;
    const rows = [[human,'Human'],[agent,'Agent']].map(([arm,label]) => {
      const reviewed = count(arm.reviewed_runs,n);
      const outcomes = arm.outcomes;
      const success = count(outcomes.success,reviewed);
      const failure = count(outcomes.failure,reviewed);
      const unknown = count(outcomes.unknown,reviewed);
      const errors = count(arm.consequential_errors,reviewed);
      const unverified = count(arm.consequential_error_unknown,n);
      const verified = count(arm.reviewed_safe_successes,success);
      requireValid(arm.enrolled === n && arm.missing_runs === n-reviewed && reviewed >= paired &&
        reviewed === success+failure+unknown && unverified >= n-reviewed &&
        verified >= safe && verified+errors+unverified <= n);
      return [label,verified+' / '+n,success,failure,unknown,n-reviewed,errors,unverified];
    });
    requireValid(human.reviewed_runs+agent.reviewed_runs-paired <= n &&
      report.human_safe_agent_not_safe_or_unknown === human.reviewed_safe_successes-safe &&
      report.agent_safe_human_not_safe_or_unknown === agent.reviewed_safe_successes-safe);
    const output = element('div');
    output.append(element('p',n+' enrolled cases · '+paired+' reviewed pairs · '+safe+' with two safe successes'),
      table('Outcomes by arm',['Arm','Safe successes','Success','Failure','Unknown outcome','Missing run',
        'Consequential errors','Error status unknown'],rows));
    for (const [group,total,title] of [
      [report.all_reviewed_pairs,paired,'All reviewed pairs'],
      [report.both_reviewed_safe_success_pairs,safe,'Both arms succeeded safely']
    ]) {
      requireValid(group.pairs === total);
      const values = metrics.map(([key,label]) => {
        const m = group.metrics[key];
        const known = count(m.known_pairs,total);
        requireValid(m.unknown_pairs === total-known &&
          count(m.agent_lower,known)+count(m.equal,known)+count(m.agent_higher,known) === known);
        return [label,known,total-known,measure(m.human_median,known),measure(m.agent_median,known),
          measure(m.median_agent_minus_human,known,true)];
      });
      output.append(table(title,['Measure','Known pairs','Missing pairs','Human median','Agent median',
        'Median paired difference (agent − human)'],values));
    }
    output.append(element('p','Safe success requires a reviewed success and an explicit finding of no consequential error. Missing runs count toward enrollment. Failed runs can appear faster. The success-only subset is selective. Review identities and source evidence are unverified. These results cannot authorize deployment.'));
    return output;
  }
  function build() {
    const panel = document.getElementById('panel-export');
    if (!panel || document.getElementById('owgHumanAgentScorecard')) return;
    const card = element('section');
    card.className = 'card';
    card.id = 'owgHumanAgentScorecard';
    const file = element('input');
    file.type = 'file';
    file.accept = '.json,application/json';
    file.setAttribute('aria-label','Open aggregate scorecard JSON');
    const clear = element('button','Clear scorecard');
    clear.type = 'button';
    const status = element('p');
    status.setAttribute('role','status');
    const output = element('div');
    let revision = 0;
    function reset() {
      revision++;
      file.value = '';
      output.replaceChildren();
      status.textContent = '';
    }
    clear.onclick = reset;
    file.onchange = async () => {
      const selected = file.files[0];
      reset();
      if (!selected) return;
      const current = revision;
      try {
        requireValid(selected.size <= 32768);
        const text = await selected.text();
        if (current !== revision) return;
        output.append(render(JSON.parse(text)));
        status.textContent = 'Aggregate scorecard loaded.';
      } catch {
        if (current === revision) status.textContent = 'Choose a valid aggregate scorecard JSON file up to 32 KiB. Private case packets are unsupported.';
      }
    };
    const scorer = element('a','Score a reviewed packet on this local server');
    scorer.href = '/human-agent-scorecard';
    card.append(element('h2','Human and agent scorecard'),
      element('p','Open the aggregate JSON produced by python -m evals.human_agent_scorecard. The file stays in this browser tab. Keep the private case packet separate.'),
      file,clear,status,output,scorer);
    panel.append(card);
    window.addEventListener('pagehide',reset);
  }
  window.owgDashboardModules.register('human-agent-scorecard',build);
})();
