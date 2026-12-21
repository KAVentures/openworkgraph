'use strict';

/** Opt-in PR merge coordinator. Executed ONLY from trusted default-branch code.
 *
 * Never checkout PR head or evaluate PR supplied scripts. A contributor with
 * same-repo write access must add an exact-HEAD opt-in token to the PR body:
 *   <!-- OWG-MERGE-ON-GREEN:<40-hex-head-sha> -->
 *
 * Drafts, unresolved reviews, missing exact-head CI, forks, and unstable
 * mergeability all fail closed. This is not a replacement for branch rules.
 */
const REQUIRED_WORKFLOWS = Object.freeze([
  'tests', 'scale-acceptance', 'explorer-accessibility',
  'starter-runtimes', 'packaged-launch-smoke', 'tester-release',
]);
const REQUIRED_TEST_JOBS = Object.freeze([
  'pytest (ubuntu-latest, 3.11)',
  'pytest (macos-latest, 3.11)',
  'pytest (windows-latest, 3.11)',
  'process-collaboration',
  'browser-js',
  'gateway-container',
  'chatgpt-plugin-container',
]);
const OPT_IN_PREFIX = '<!-- OWG-MERGE-ON-GREEN:';
const HELDOUT_WORKFLOW_NAME = 'heldout-runtime-acceptance';
const HELDOUT_WORKFLOW_PATH = '.github/workflows/heldout-runtime-acceptance.yml';
const HELDOUT_BRANCH_PREFIX = 'feat/r17-blind-holdout-acceptance-';
// This exact reviewed workflow has one job, guarded by startsWith(head_ref,
// HELDOUT_BRANCH_PREFIX). Pin its blob: changes to its scope must be reviewed;
// an arbitrary skipped job or workflow is never an acceptance result.
const HELDOUT_SCOPE_BLOB = '4e8ddb0002d6780247109e6d36c54e30eb65b28d';

const ENTERPRISE_BRANCHES = Object.freeze([
    "feat/enterprise-databricks-approved-views",
    "feat/enterprise-snowflake-approved-views",
    "feat/enterprise-netsuite-suiteql-events",
    "feat/enterprise-workday-raas-events",
    "feat/enterprise-oracle-fusion-procurement",
    "feat/enterprise-new-provider-crosswalk-batch",
    "feat/enterprise-bigquery-approved-views",
    "feat/enterprise-reviewed-ingestion-tuning",
    "feat/enterprise-ingestion-run-ledger",
    "feat/enterprise-source-onboarding-readiness",
    "feat/enterprise-retained-integrity-review",
    "feat/enterprise-zendesk-ticket-audits",
    "feat/enterprise-committed-window-coverage",
    "feat/enterprise-reviewed-case-exclusions",
    "integration/enterprise-historical-recovery-current",
    "integration/enterprise-monitoring-recovery-current",
    "integration/enterprise-fleet-current",
    "feat/enterprise-reviewed-catchup",
    "feat/enterprise-routine-intent-reconciliation",
    "feat/enterprise-reviewed-followup-packets-20261127",
    "feat/enterprise-followup-evidence-reassessment-20261127",
    "feat/enterprise-guided-reassessment-20261127",
    "feat/enterprise-followup-mapping-workbench-20261127",
    "feat/enterprise-mapping-feasibility-20261127",
    "codex/owg-preservation-1638"
  ]);
const SCOPED_WORKFLOWS = Object.freeze({
  [HELDOUT_WORKFLOW_NAME]: Object.freeze({
    path: HELDOUT_WORKFLOW_PATH, blob: HELDOUT_SCOPE_BLOB,
    applies: pr => pr.head.ref.toLowerCase().startsWith(HELDOUT_BRANCH_PREFIX),
  }),
  'enterprise-stack-acceptance': Object.freeze({
    path: '.github/workflows/enterprise-stack-acceptance.yml',
    blob: '69098f0902c9700edf5f3df8f53a9e04f282b794',
    applies: pr => pr.head.ref.toLowerCase().startsWith('integration/enterprise-connectors-') ||
      ENTERPRISE_BRANCHES.includes(pr.head.ref.toLowerCase()),
  }),
  'procurement-draft-integration': Object.freeze({
    path: '.github/workflows/procurement-draft-integration.yml',
    blob: '71b7fc1b6d847621b5c56c002810d4fde014a00e',
    applies: pr => pr.draft !== false,
  }),
});

function inapplicableScopedSkip(pr, run) {
  if (!Object.hasOwn(SCOPED_WORKFLOWS, run.name) ||
      typeof pr.head.ref !== 'string' || !pr.head.ref) return null;
  const scope = SCOPED_WORKFLOWS[run.name];
  return !scope.applies(pr) && run.path === scope.path &&
    run.head_branch === pr.head.ref && run.head_sha === pr.head.sha &&
    run.event === 'pull_request' && run.status === 'completed' && run.conclusion === 'skipped'
    ? scope : null;
}

async function verifyScopedWorkflow({github, owner, repo, mainSha, pr, scope}) {
  try {
    const results = await Promise.all([mainSha, pr.head.sha].map(ref =>
      github.rest.repos.getContent({owner, repo, path: scope.path, ref})));
    return results.every(({data}) =>
      data && data.type === 'file' && data.sha === scope.blob);
  } catch {
    return false;
  }
}

function exactOptIn(pr) {
  return String(pr.body || '').includes(OPT_IN_PREFIX + pr.head.sha + ' -->');
}

function latestRunsForHead(runs, sha) {
  const grouped = new Map();
  for (const run of runs || []) {
    if (run.head_sha !== sha || run.event !== 'pull_request' ||
        !REQUIRED_WORKFLOWS.includes(run.name)) continue;
    const current = grouped.get(run.name);
    if (!current || Number(run.id) > Number(current.id) ||
        (run.id === current.id && Number(run.run_attempt) > Number(current.run_attempt))) {
      grouped.set(run.name, run);
    }
  }
  return grouped;
}

function latestSpecializedRunsForHead(runs, sha) {
  const grouped = new Map();
  for (const run of runs || []) {
    // Draft smoke is not a release acceptance check; every other triggered
    // PR-specific workflow must pass on the exact same commit.
    if (run.head_sha !== sha || run.event !== 'pull_request' ||
        REQUIRED_WORKFLOWS.includes(run.name) || run.name === 'draft-smoke') continue;
    const current = grouped.get(run.name);
    if (!current || Number(run.id) > Number(current.id) ||
        (run.id === current.id && Number(run.run_attempt) > Number(current.run_attempt))) {
      grouped.set(run.name, run);
    }
  }
  return grouped;
}

function latestReviewStates(reviews) {
  const state = new Map();
  for (const review of reviews || []) {
    const author = review.user?.login;
    if (!author || !['APPROVED', 'CHANGES_REQUESTED', 'DISMISSED'].includes(review.state)) continue;
    state.set(author, review.state);
  }
  return state;
}

function decision({pr, owner, repo, workflowRuns, testJobs, reviewThreads, hasMoreReviewThreads,
                   reviews, upToDateWithMain, verifiedInapplicableScopes = new Set()}) {
  if (!pr || pr.state !== 'open' || pr.number === 1) return 'closed-or-excluded';
  if (pr.base?.ref !== 'main' || pr.base?.repo?.full_name !== owner + '/' + repo ||
      pr.head?.repo?.full_name !== owner + '/' + repo) return 'cross-repository-or-base';
  if (pr.draft || !exactOptIn(pr)) return 'draft-or-not-explicitly-opted-in';
  // Opt-in cannot override an explicit outstanding author acceptance blocker.
  if (/\b(?:INCOMPLETE|NOT YET ACCEPTED|DO NOT MERGE)\b/i.test(pr.body || ''))
    return 'author-explicit-acceptance-blocker';
  if (pr.mergeable !== true || pr.mergeable_state !== 'clean') return 'not-cleanly-mergeable';
  if (upToDateWithMain !== true) return 'not-tested-against-current-main';
  if ((pr.requested_reviewers || []).length || (pr.requested_teams || []).length)
    return 'review-still-requested';
  if (hasMoreReviewThreads || (reviewThreads || []).some(t => !t.isResolved))
    return 'unresolved-or-unread-review-threads';
  if ([...latestReviewStates(reviews).values()].includes('CHANGES_REQUESTED'))
    return 'changes-requested';
  const workflows = latestRunsForHead(workflowRuns, pr.head.sha);
  for (const name of REQUIRED_WORKFLOWS) {
    const run = workflows.get(name);
    if (!run || run.status !== 'completed' || run.conclusion !== 'success')
      return 'incomplete-exact-head-workflow:' + name;
  }
  const specialized = latestSpecializedRunsForHead(workflowRuns, pr.head.sha);
  // A branch for which the heldout runtime suite applies must have its
  // successful exact-head run even when GitHub omits it from a listing.
  if (typeof pr.head.ref === 'string' && pr.head.ref.toLowerCase().startsWith(HELDOUT_BRANCH_PREFIX) &&
      !specialized.has(HELDOUT_WORKFLOW_NAME))
    return 'incomplete-specialized-workflow:' + HELDOUT_WORKFLOW_NAME;
  for (const [name, run] of specialized) {
    if (verifiedInapplicableScopes.has(name) && inapplicableScopedSkip(pr, run)) continue;
    if (run.status !== 'completed' || run.conclusion !== 'success')
      return 'incomplete-specialized-workflow:' + name;
  }
  const jobNames = new Map((testJobs || []).map(j => [j.name, j]));
  for (const name of REQUIRED_TEST_JOBS) {
    const job = jobNames.get(name);
    if (!job || job.status !== 'completed' || job.conclusion !== 'success')
      return 'incomplete-native-test-job:' + name;
  }
  return null;
}

async function run({github, context, core}) {
  const {owner, repo} = context.repo;
  const signal = context.payload.workflow_run;
  if (signal && (signal.event !== 'pull_request' || signal.conclusion !== 'success' ||
                 signal.head_repository?.full_name !== owner + '/' + repo)) {
    core.info('Ignoring unrelated or unsuccessful workflow completion.');
    return;
  }
  let ids = [];
  if (signal) {
    // Re-query source of truth: the workflow payload can omit associated PRs.
    const related = await github.rest.repos.listPullRequestsAssociatedWithCommit({
      owner, repo, commit_sha: signal.head_sha,
    });
    ids = related.data.filter(p => p.state === 'open' && p.head?.sha === signal.head_sha)
                      .map(p => p.number);
  } else if (context.eventName === 'pull_request_target') {
    const item = context.payload.pull_request;
    if (item) ids = [item.number];
  } else if (context.eventName === 'schedule') {
    // An eventual-consistency fallback: GitHub may not have refreshed
    // mergeability when the final CI workflow completion event arrives.
    // Scan only open PRs, then opt in and exact-head-gate each one again.
    const open = await github.paginate(github.rest.pulls.list, {
      owner, repo, state: 'open', base: 'main', per_page: 100,
    });
    ids = open.filter(item => !item.draft && exactOptIn(item)).map(item => item.number);
  }
  for (const number of [...new Set(ids)]) {
    const response = await github.rest.pulls.get({owner, repo, pull_number: number});
    const pr = response.data;
    if (pr.draft || !exactOptIn(pr) || pr.state !== 'open') {
      core.info('PR #' + number + ': no current-head merge approval or still draft.');
      continue;
    }
    if (pr.base?.ref !== 'main' || pr.head?.repo?.full_name !== owner + '/' + repo) continue;
    const runs = await github.paginate(github.rest.actions.listWorkflowRunsForRepo, {
      owner, repo, branch: pr.head.ref, event: 'pull_request', per_page: 100,
    });
    const selected = latestRunsForHead(runs, pr.head.sha);
    const testRun = selected.get('tests');
    const jobs = testRun ? await github.paginate(github.rest.actions.listJobsForWorkflowRun, {
      owner, repo, run_id: testRun.id, per_page: 100,
    }) : [];
    const rv = await github.paginate(github.rest.pulls.listReviews, {
      owner, repo, pull_number: number, per_page: 100,
    });
    const data = await github.graphql(`query($owner:String!,$repo:String!,$number:Int!) {
      repository(owner:$owner,name:$repo) { pullRequest(number:$number) {
        reviewThreads(first:100) { pageInfo { hasNextPage } nodes { isResolved } }
      } } }`, {owner, repo, number});
    const reviewThreads = data.repository?.pullRequest?.reviewThreads;
    if (!reviewThreads) {
      core.info('PR #' + number + ': unavailable review threads; refuse.');
      continue;
    }
    // Require this head to *contain* the current main commit, rather than
    // accepting green checks tested before another PR changed main.
    const mainSha = (await github.rest.repos.getBranch({owner, repo, branch: 'main'})).data.commit.sha;
    const comparison = await github.rest.repos.compareCommits({
      owner, repo, base: mainSha, head: pr.head.sha,
    });
    const upToDateWithMain = ['ahead', 'identical'].includes(comparison.data.status);
    // Re-fetch immediately before evaluating and attempting merge; the exact
    // SHA is also enforced atomically by GitHub's merge API.
    const current = (await github.rest.pulls.get({owner, repo, pull_number: number})).data;
    // The test jobs, reviews and main comparison above belong to the initial
    // head. A concurrently pushed, separately opted-in head must start over.
    if (current.head?.sha !== pr.head.sha || current.head?.ref !== pr.head.ref) {
      core.info('PR #' + number + ': head changed during validation; retry later.');
      continue;
    }
    const verifiedInapplicableScopes = new Set();
    for (const [name, run] of latestSpecializedRunsForHead(runs, current.head.sha)) {
      const scope = inapplicableScopedSkip(current, run);
      if (scope && await verifyScopedWorkflow({github, owner, repo, mainSha, pr: current, scope}))
        verifiedInapplicableScopes.add(name);
    }
    const reason = decision({
      pr: current, owner, repo, workflowRuns: runs, testJobs: jobs,
      reviewThreads: reviewThreads.nodes,
      hasMoreReviewThreads: reviewThreads.pageInfo.hasNextPage,
      reviews: rv, upToDateWithMain, verifiedInapplicableScopes,
    });
    if (reason) {
      core.info('PR #' + number + ': no merge (' + reason + ')');
      continue;
    }
    // If main changed while checks and reviews were read, refuse this
    // iteration. GitHub itself atomically enforces the PR head SHA.
    if ((await github.rest.repos.getBranch({owner, repo, branch: 'main'})).data.commit.sha !== mainSha) {
      core.info('PR #' + number + ': main moved during validation; retry later.');
      continue;
    }
    const result = await github.rest.pulls.merge({
      owner, repo, pull_number: number, sha: current.head.sha, merge_method: 'squash',
    });
    core.info('Safely merged opted-in PR #' + number + ' as ' + result.data.sha);
  }
}

module.exports = {REQUIRED_WORKFLOWS, REQUIRED_TEST_JOBS, OPT_IN_PREFIX,
  HELDOUT_WORKFLOW_PATH, HELDOUT_SCOPE_BLOB, SCOPED_WORKFLOWS, ENTERPRISE_BRANCHES,
  exactOptIn, latestRunsForHead, latestSpecializedRunsForHead, latestReviewStates, decision, run};
