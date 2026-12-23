# CI throughput: operating rules and tools (#1712)

Coverage is never reduced to go faster. Which jobs run on draft vs ready PRs is described in
[CI_DRAFT_RUNNER_POLICY.md](CI_DRAFT_RUNNER_POLICY.md). These rules keep the Actions queue bounded while every required
workflow still runs on the exact tree that merges.

## Operating rules

- Develop in **draft** pull requests. Draft syntax checks are not acceptance.
- Keep **one or two** pull requests ready for review at a time. Stacked or intermediate PRs stay draft until the
  PR below them merges; retarget them to `main` afterwards.
- Do not push an empty commit, close and reopen, or re-run a full matrix only to re-check unchanged functionality.
  Re-run a job only when it died before any test ran (checkout, install, runner loss).
- An integration batch has one selected candidate per lane. Choose the batch path or the constituent path, never
  both at once. Source PRs stay open until functional preservation is verified (#1638).
- Never cancel runs on `main`, on the selected candidate, for unrelated workflows or for active worker-owned work.
  Cancelling runs of PRs that a candidate supersedes needs a reviewed dry-run plan and separate approval.

## How the native suite runs

`tests.yml` splits the suite by whole test file into isolated jobs: 6 on Linux, 5 on Windows, 3 on macOS. Each is
one ordinary serial pytest run in its own checkout. It imports the complete suite first (about 15 seconds), so its
tests start from the same state as in an unsharded run, and then runs only its own files. On Linux every shard runs twice in the same checkout and then
checks that no repository database was written.

The required checks keep their names, `pytest (<os>, 3.11)`. Each one compares its shards with what an unsharded
pytest collects on that system, and fails unless every collected test ran exactly once, on one commit, and passed.

- **New test files need no bookkeeping.** They count as an average file until measured.
- **To rebalance,** download the `junit-*` artifacts of a run and pass them to
  `python -m scripts.ci_native_shards durations <report.xml> ...`. It rewrites `tests/ci_test_durations.json`, which
  affects balance only, never what runs.
- **To change a shard count,** change both `include` lists in `tests.yml` and the shard list or its exclusions.
- **To run one shard locally:** `python -m scripts.ci_native_shards run --shard 2 --shards 6`.

Shards cannot notice one test file changing state that a file in another shard relies on. `native-full-suite.yml`
runs the whole suite in one process every night for that.

A main build is published only after `tests.yml` passes for that exact commit. The publisher waits up to about five
and a half hours and stops early when main moves on.

## Tools

### Measured test-duration inventory and shard plan

```
python scripts/ci_test_duration_inventory.py report.xml [more.xml ...] --shards 4 --tests-dir tests --json plan.json
```

Reads `pytest --junitxml` reports, sums measured seconds per test file and plans whole-file shards (longest first
onto the lightest shard, deterministic). The plan is verified before it is printed: every test ID in exactly one
shard, none missing or duplicated. Files no report measured are listed as `unmeasured_files`, not guessed. The
output never claims a speed-up; measure real sharded runs (wall time, queue time, runner minutes) before doing so.

To run one shard of a verified plan (for a sharding pilot), use
`python scripts/run_test_shard.py plan.json <n> [-- pytest args]`. It refuses an unverified plan, checks that the
shards cover every current test file exactly once, and puts files the plan never measured (or that are new) in
shard 1, so a sharded run never leaves a test file out.

### Dry-run supersession plan

```
python scripts/ci_supersession_plan.py --candidate-ref integration/<lane> --sources 1701 1702 \
    --expected-head 1701=<sha> --expected-head 1702=<sha> --json plan.json
```

Lists active `pull_request` runs of the source PRs whose exact head is contained in the candidate. Anything
uncertain (moved head, closed or fork PR, other SHA, default branch or candidate run, run shared with another PR)
is kept with a reason. It cancels nothing; recheck heads, ancestry and run status immediately before any approved
cancellation.

### Failed-batch isolation and one candidate per lane

```
python scripts/ci_batch_isolation.py split --sources 1701 1702 1703 1704 --groups 1702,1703
python scripts/ci_batch_isolation.py lanes --candidates integration/a-1:a integration/b-1:b
```

`split` proposes the next two sub-batches after a batch fails, never separating sources that must travel
together (stacked PRs), deterministically, until one unit is isolated. `lanes` exits non-zero when a lane has more
than one selected candidate. Both only plan; nothing is built, run or cancelled.

## Measured input

Every shard in `tests.yml` writes a JUnit report to the runner temp directory (not the checkout) and uploads it as
`junit-<os>-<shard>` for 14 days, also when tests fail.

## Not decided here

- Runner capacity (GitHub-hosted concurrency or larger runners) is a plan and billing decision. Untrusted PR code
  must not run on persistent self-hosted runners.
