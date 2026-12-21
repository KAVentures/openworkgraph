import test from 'node:test';
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';

const require = createRequire(import.meta.url);
const mod = require('../../.github/scripts/merge_on_green.cjs');
const sha = 'a'.repeat(40);

function pr(overrides={}) {
  return {
    number: 700, state: 'open', draft: false, mergeable: true, mergeable_state: 'clean',
    head: {sha, ref: 'feat/safe-branch', repo: {full_name: 'KAVentures/openworkgraph'}},
    base: {ref: 'main', repo: {full_name: 'KAVentures/openworkgraph'}},
    body: `<!-- OWG-MERGE-ON-GREEN:${sha} -->`,
    requested_reviewers: [], requested_teams: [], ...overrides,
  };
}
function workflows() {
  return mod.REQUIRED_WORKFLOWS.map((name, i) =>
    ({id: 100 + i, name, head_sha: sha, event: 'pull_request', status: 'completed',
      conclusion: 'success', run_attempt: 1}));
}
function jobs() {
  return mod.REQUIRED_TEST_JOBS.map((name, i) =>
    ({id: i + 200, name, status: 'completed', conclusion: 'success'}));
}
function options(overrides={}) {
  return {pr: pr(), owner: 'KAVentures', repo: 'openworkgraph',
    workflowRuns: workflows(), testJobs: jobs(), reviewThreads: [],
    hasMoreReviewThreads: false, reviews: [], upToDateWithMain: true, ...overrides};
}
function verdict(overrides={}) {return mod.decision(options(overrides));}

test('fully green explicit same-head opt-in is eligible, including native job matrix', () => {
  assert.equal(verdict(), null);
  assert.equal(mod.REQUIRED_WORKFLOWS.length, 6);
  assert.equal(mod.REQUIRED_TEST_JOBS.length, 7);
});

test('no draft, closed, rollback, fork or unrelated base is ever merged', () => {
  assert.match(verdict({pr: pr({draft: true})}), /draft/);
  assert.match(verdict({pr: pr({number: 1})}), /closed-or-excluded/);
  assert.match(verdict({pr: pr({state: 'closed'})}), /closed-or-excluded/);
  assert.match(verdict({pr: pr({head: {...pr().head, repo: {full_name:'attacker/fork'}}})}),
    /cross-repository/);
  assert.match(verdict({pr: pr({base: {ref:'develop', repo:{full_name:'KAVentures/openworkgraph'}}})}),
    /cross-repository/);
});

test('exact SHA approval is never inherited by a new commit', () => {
  const changed = pr({head: {...pr().head, sha: 'b'.repeat(40)}});
  assert.match(verdict({pr: changed}), /not-explicitly-opted-in/);
  assert.match(verdict({pr: pr({body: '<!-- OWG-MERGE-ON-GREEN: -->'})}), /not-explicitly-opted-in/);
  assert.match(verdict({pr: pr({body: ''})}), /not-explicitly-opted-in/);
});

test('latest failed or pending run supersedes an older green one', () => {
  const runs = workflows();
  runs.push({...runs[0], id: 900, conclusion: null, status: 'in_progress'});
  assert.match(verdict({workflowRuns: runs}), /incomplete-exact-head-workflow:tests/);
  runs.at(-1).status = 'completed';
  runs.at(-1).conclusion = 'failure';
  assert.match(verdict({workflowRuns: runs}), /incomplete-exact-head-workflow:tests/);
  runs.at(-1).conclusion = 'success';
  assert.equal(verdict({workflowRuns: runs}), null);
});

test('missing workflow or one native platform test can never pass', () => {
  assert.match(verdict({workflowRuns: workflows().filter(r => r.name !== 'scale-acceptance')}),
    /scale-acceptance/);
  assert.match(verdict({testJobs: jobs().filter(j => !j.name.includes('windows-latest'))}),
    /windows-latest/);
  assert.match(verdict({testJobs: jobs().map(j => j.name.includes('macos') ?
    {...j, conclusion:'skipped'} : j)}), /macos-latest/);
});

test('review requests, outstanding threads and change requests block', () => {
  assert.match(verdict({pr: pr({requested_reviewers: [{login:'reviewer'}]})}), /review-still-requested/);
  assert.match(verdict({reviewThreads: [{isResolved:false}]}), /unresolved/);
  assert.match(verdict({hasMoreReviewThreads: true}), /unresolved/);
  assert.match(verdict({reviews: [{user:{login:'reviewer'},state:'CHANGES_REQUESTED'}]}), /changes-requested/);
  assert.equal(verdict({reviews: [
    {user:{login:'reviewer'},state:'CHANGES_REQUESTED'},
    {user:{login:'reviewer'},state:'APPROVED'},
  ]}), null);
});

test('green CI before a main-branch merge is not good enough', () => {
  assert.match(verdict({upToDateWithMain: false}), /not-tested-against-current-main/);
  assert.match(verdict({upToDateWithMain: undefined}), /not-tested-against-current-main/);
});

test('unresolved mergeability is always a refusal, even with green CI', () => {
  assert.match(verdict({pr: pr({mergeable:false})}), /mergeable/);
  assert.match(verdict({pr: pr({mergeable_state:'unstable'})}), /mergeable/);
  assert.match(verdict({pr: pr({mergeable:null})}), /mergeable/);
});

test('run ignores unsuccessful workflow signals before contacting any PR API', async () => {
  let touched = false;
  const github = {rest: {repos: {listPullRequestsAssociatedWithCommit: async () => {
    touched = true;
    throw Error('must not be called');
  }}}};
  await mod.run({github, context: {
    repo: {owner:'KAVentures',repo:'openworkgraph'},
    payload: {workflow_run: {event:'pull_request',conclusion:'failure',
      head_repository:{full_name:'KAVentures/openworkgraph'}}},
  }, core:{info: () => {}}});
  assert.equal(touched, false);
});

test('coordinator passes exact head to GitHub merge only after refreshed gates', async () => {
  const approved = pr();
  const merges = [], notices = [];
  const listRuns = async () => {}, listJobs = async () => {}, listReviews = async () => {};
  const github = {
    rest: {
      repos: {
        listPullRequestsAssociatedWithCommit: async () => ({
          data: [{number:700, state:'open', head:{sha}}],
        }),
        getBranch: async () => ({data:{commit:{sha:'main-head'}}}),
        compareCommits: async () => ({data:{status:'ahead'}}),
      },
      pulls: {
        get: async () => ({data:approved}),
        listReviews,
        merge: async arg => {merges.push(arg);return {data:{sha:'merged-sha'}};},
      },
      actions: {listWorkflowRunsForRepo:listRuns, listJobsForWorkflowRun:listJobs},
    },
    paginate: async fn => fn === listRuns ? workflows() :
      fn === listJobs ? jobs() : fn === listReviews ? [] : Promise.reject(Error('unexpected endpoint')),
    graphql: async () => ({repository:{pullRequest:{reviewThreads:{
      pageInfo:{hasNextPage:false}, nodes:[],
    }}}}),
  };
  const context = {repo:{owner:'KAVentures',repo:'openworkgraph'},
    payload:{workflow_run:{
      event:'pull_request', conclusion:'success', head_sha:sha,
      head_repository:{full_name:'KAVentures/openworkgraph'},
    }}};
  await mod.run({github,context,core:{info:line=>notices.push(line)}});
  assert.equal(merges.length,1);
  assert.equal(merges[0].sha,sha);
  assert.equal(merges[0].merge_method,'squash');
  assert.equal(merges[0].pull_number,700);
  assert.ok(notices.some(line=>line.includes('Safely merged')));

  // A newer commit revokes approval without any need to reconfigure the bot.
  approved.head.sha='b'.repeat(40);
  await mod.run({github,context,core:{info:line=>notices.push(line)}});
  assert.equal(merges.length,1);
});

test('specialized acceptance workflows fail closed on pending, failed and skipped runs', () => {
  const extra = {id: 999, name:'Root-cause evidence acceptance', head_sha:sha,
    event:'pull_request', status:'completed', conclusion:'success', run_attempt:1};
  assert.equal(verdict({workflowRuns:[...workflows(),extra]}), null);
  assert.match(verdict({workflowRuns:[...workflows(),{...extra,status:'queued',conclusion:null}]}),
    /incomplete-specialized-workflow:Root-cause evidence acceptance/);
  assert.match(verdict({workflowRuns:[...workflows(),{...extra,conclusion:'failure'}]}),
    /incomplete-specialized-workflow:Root-cause evidence acceptance/);
  assert.match(verdict({workflowRuns:[...workflows(),{...extra,conclusion:'skipped'}]}),
    /incomplete-specialized-workflow:Root-cause evidence acceptance/);
  assert.equal(verdict({workflowRuns:[...workflows(),
    {...extra,name:'draft-smoke',conclusion:'skipped'}]}), null);
});

test('latest specialized failure supersedes a green run; unrelated commits cannot block', () => {
  const extra = {id: 999, name:'Workspace activity case filter acceptance',
    head_sha:sha,event:'pull_request',status:'completed',conclusion:'success',run_attempt:1};
  const oldGreen = {...extra,id:998};
  assert.match(verdict({workflowRuns:[...workflows(),oldGreen,{...extra,conclusion:'failure'}]}),
    /incomplete-specialized-workflow/);
  assert.equal(verdict({workflowRuns:[...workflows(),extra,
    {...extra,id:1000,head_sha:'b'.repeat(40),conclusion:'failure'}]}), null);
});

test('explicit incomplete or do-not-merge acceptance blocks override exact-head approval', () => {
  for (const body of [
    `**INCOMPLETE — DO NOT MERGE YET**\\n<!-- OWG-MERGE-ON-GREEN:${sha} -->`,
    `NOT YET ACCEPTED: independent validation missing.\\n<!-- OWG-MERGE-ON-GREEN:${sha} -->`,
    `DO NOT MERGE without provider acceptance.\\n<!-- OWG-MERGE-ON-GREEN:${sha} -->`,
  ]) {
    assert.match(verdict({pr:pr({body})}), /author-explicit-acceptance-blocker/);
  }
});

test('reviewed heldout workflow hash pins the exact applicability contract', () => {
  const b = readFileSync(new URL('../../' + mod.HELDOUT_WORKFLOW_PATH, import.meta.url));
  assert.equal(createHash('sha1').update('blob ' + b.length).update(Buffer.from([0])).update(b).digest('hex'),
    mod.HELDOUT_SCOPE_BLOB, 'Re-review the exact scope policy before changing the workflow pin');
});

test('only an exact proven inapplicable heldout skip can be accepted', () => {
  const run = {id: 900, name:'heldout-runtime-acceptance', path:mod.HELDOUT_WORKFLOW_PATH,
    head_branch:pr().head.ref, head_sha:sha, event:'pull_request', status:'completed', conclusion:'skipped'};
  const withRun = (r, overrides={}) => verdict({workflowRuns:[...workflows(),r], ...overrides});
  assert.match(withRun(run), /incomplete-specialized-workflow/);
  assert.equal(withRun(run, {verifiedInapplicableScopes:new Set(['heldout-runtime-acceptance'])}), null);
  for (const r of [{...run,path:'other.yml'}, {...run,name:'other'}, {...run,head_branch:'different'},
    {...run,conclusion:'failure'}, {...run,conclusion:'cancelled'}, {...run,status:'in_progress'}]) {
    assert.match(withRun(r,{verifiedInapplicableScopes:new Set(['heldout-runtime-acceptance'])}), /incomplete-specialized-workflow/);
  }
  const applicable = pr({head:{...pr().head,ref:'feat/r17-blind-holdout-acceptance-candidate'}});
  assert.match(withRun({...run,head_branch:applicable.head.ref}, {pr:applicable,verifiedInapplicableScopes:new Set(['heldout-runtime-acceptance'])}), /heldout-runtime-acceptance/);
  assert.match(verdict({pr:applicable}), /heldout-runtime-acceptance/);
  const applicableMixedCase = pr({head:{...pr().head,ref:'FEAT/R17-BLIND-HOLDOUT-ACCEPTANCE-candidate'}});
  assert.match(verdict({pr:applicableMixedCase}), /heldout-runtime-acceptance/);
  assert.match(withRun({...run,head_branch:applicableMixedCase.head.ref}, {pr:applicableMixedCase,verifiedInapplicableScopes:new Set(['heldout-runtime-acceptance'])}), /heldout-runtime-acceptance/);
  assert.equal(withRun({...run,head_branch:applicable.head.ref,conclusion:'success'}, {pr:applicable}), null);
});

test('coordinator checks exact trusted and candidate workflow blobs before accepting heldout skip', async () => {
  const approved = pr(), merges = [], requests = [];
  const skip = {id:900,name:'heldout-runtime-acceptance',path:mod.HELDOUT_WORKFLOW_PATH,
    head_branch:approved.head.ref,head_sha:sha,event:'pull_request',status:'completed',conclusion:'skipped'};
  const runs=async()=>{}, listJobs=async()=>{}, reviews=async()=>{};
  let verified=true;
  const github={rest:{
    repos:{
      listPullRequestsAssociatedWithCommit:async()=>({data:[{number:700,state:'open',head:{sha}}]}),
      getBranch:async()=>({data:{commit:{sha:'main-head'}}}),
      compareCommits:async()=>({data:{status:'ahead'}}),
      getContent:async arg=>{requests.push(arg);return {data:{type:'file',sha:verified || arg.ref==='main-head' ? mod.HELDOUT_SCOPE_BLOB : 'wrong'}};},
    },
    pulls:{get:async()=>({data:approved}),listReviews:reviews,merge:async arg=>{merges.push(arg);return {data:{sha:'merged'}};}},
    actions:{listWorkflowRunsForRepo:runs,listJobsForWorkflowRun:listJobs},
  },paginate:async fn=>fn===runs?[...workflows(),skip]:fn===listJobs?jobs():fn===reviews?[]:Promise.reject(Error('unexpected')),
    graphql:async()=>({repository:{pullRequest:{reviewThreads:{pageInfo:{hasNextPage:false},nodes:[]}}}})};
  const context={repo:{owner:'KAVentures',repo:'openworkgraph'},payload:{workflow_run:{
    event:'pull_request',conclusion:'success',head_sha:sha,head_repository:{full_name:'KAVentures/openworkgraph'},
  }}};
  await mod.run({github,context,core:{info:()=>{}}});
  assert.equal(merges.length,1);
  assert.deepEqual(requests.map(r=>r.ref).sort(),[sha,'main-head'].sort());
  assert.ok(requests.every(r=>r.path===mod.HELDOUT_WORKFLOW_PATH));
  verified=false;
  await mod.run({github,context,core:{info:()=>{}}});
  assert.equal(merges.length,1,'modified candidate workflow must not gain a skip exception');
  github.rest.repos.getContent=async()=>{throw Error('unavailable');};
  await mod.run({github,context,core:{info:()=>{}}});
  assert.equal(merges.length,1,'unavailable definition must fail closed');
});

test('all reviewed workflow blobs match their exact declared scopes', () => {
  for (const [name, scope] of Object.entries(mod.SCOPED_WORKFLOWS)) {
    const b = readFileSync(new URL('../../' + scope.path, import.meta.url));
    assert.equal(createHash('sha1').update('blob ' + b.length).update(Buffer.from([0])).update(b).digest('hex'),
      scope.blob, 'Re-review exact scope policy before changing ' + name);
  }
  const ent = readFileSync(new URL('../../' + mod.SCOPED_WORKFLOWS['enterprise-stack-acceptance'].path, import.meta.url),'utf8');
  const guard = ent.split('\n').find(line => line.trim().startsWith('if: github.event_name'));
  assert.ok(guard.includes("startsWith(github.head_ref, 'integration/enterprise-connectors-')"));
  assert.deepEqual([...guard.matchAll(/github\.head_ref == '([^']+)'/g)].map(m=>m[1]), mod.ENTERPRISE_BRANCHES);
});

test('enterprise and draft-only procurement scopes never excuse applicable or unverified skipped acceptance', () => {
  for (const name of ['enterprise-stack-acceptance','procurement-draft-integration']) {
    const scope=mod.SCOPED_WORKFLOWS[name];
    const skip={id:999, name, path:scope.path, head_branch:pr().head.ref,
      head_sha:sha,event:'pull_request',status:'completed',conclusion:'skipped'};
    const opts={workflowRuns:[...workflows(),skip]};
    assert.match(verdict(opts), /incomplete-specialized-workflow/);
    const verified={verifiedInapplicableScopes:new Set([name])};
    assert.equal(verdict({...opts,...verified}),null);
    assert.match(verdict({...opts,...verified,workflowRuns:[...workflows(),{...skip,conclusion:'cancelled'}]}), /incomplete-specialized-workflow/);
    if(name==='enterprise-stack-acceptance'){
      for(const branch of [...mod.ENTERPRISE_BRANCHES,'integration/enterprise-connectors-candidate','INTEGRATION/ENTERPRISE-CONNECTORS-candidate',mod.ENTERPRISE_BRANCHES[0].toUpperCase()]){
        const applicable=pr({head:{...pr().head,ref:branch}});
        assert.match(verdict({...verified,pr:applicable,workflowRuns:[...workflows(),{...skip,head_branch:branch}]}), /incomplete-specialized-workflow/);
      }
    } else {
      assert.match(verdict({...opts,...verified,pr:pr({draft:true})}), /draft/);
    }
  }
});

test('a concurrent new opted-in head cannot reuse the old head jobs or base comparison', async () => {
  const prior = pr();
  const nextSha = 'b'.repeat(40);
  const next = pr({head:{...prior.head,sha:nextSha},body:'<!-- OWG-MERGE-ON-GREEN:'+nextSha+' -->'});
  let reads=0;
  const merges=[], notices=[];
  const listRuns=async()=>{}, listJobs=async()=>{}, listReviews=async()=>{};
  const github={rest:{
    repos:{
      listPullRequestsAssociatedWithCommit:async()=>({data:[{number:700,state:'open',head:{sha}}]}),
      getBranch:async()=>({data:{commit:{sha:'main-head'}}}),
      compareCommits:async args=>{assert.equal(args.head,sha);return {data:{status:'ahead'}};},
    },
    pulls:{
      get:async()=>({data:++reads===1?prior:next}),
      listReviews,merge:async arg=>{merges.push(arg);return {data:{sha:'merged'}};},
    },
    actions:{listWorkflowRunsForRepo:listRuns,listJobsForWorkflowRun:listJobs},
  },paginate:async fn=>fn===listRuns?[...workflows(),...workflows().map(r=>({...r,head_sha:nextSha,id:r.id+1000}))]:
      fn===listJobs?jobs():fn===listReviews?[]:Promise.reject(Error('unexpected')),
    graphql:async()=>({repository:{pullRequest:{reviewThreads:{pageInfo:{hasNextPage:false},nodes:[]}}}})};
  const context={repo:{owner:'KAVentures',repo:'openworkgraph'},payload:{workflow_run:{
    event:'pull_request',conclusion:'success',head_sha:sha,head_repository:{full_name:'KAVentures/openworkgraph'},
  }}};
  await mod.run({github,context,core:{info:x=>notices.push(x)}});
  assert.equal(merges.length,0);
  assert.ok(notices.some(x=>x.includes('head changed during validation')));
});
