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

## Tools

### Measured test-duration inventory and shard plan

```
python scripts/ci_test_duration_inventory.py report.xml [more.xml ...] --shards 4 --tests-dir tests --json plan.json
```

Reads `pytest --junitxml` reports, sums measured seconds per test file and plans whole-file shards (longest first
onto the lightest shard, deterministic). The plan is verified before it is printed: every test ID in exactly one
shard, none missing or duplicated. Files no report measured are listed as `unmeasured_files`, not guessed. The
output never claims a speed-up; measure real sharded runs (wall time, queue time, runner minutes) before doing so.

### Dry-run supersession plan

```
python scripts/ci_supersession_plan.py --candidate-ref integration/<lane> --sources 1701 1702 \
    --expected-head 1701=<sha> --expected-head 1702=<sha> --json plan.json
```

Lists active `pull_request` runs of the source PRs whose exact head is contained in the candidate. Anything
uncertain (moved head, closed or fork PR, other SHA, default branch or candidate run, run shared with another PR)
is kept with a reason. It cancels nothing; recheck heads, ancestry and run status immediately before any approved
cancellation.

## Measured input

The native `pytest` matrix in `tests.yml` writes a JUnit report to the runner temp directory (not the checkout)
and uploads it as the `junit-<os>` artifact for 14 days, also when tests fail. Download those artifacts and pass
them to the inventory script. The suite, its repeat run and the no-database-write check are unchanged.

## Not decided here

- Whether to pilot sharding on isolated native jobs changes shared workflows and needs maintainer approval.
- Runner capacity (GitHub-hosted concurrency or larger runners) is a plan and billing decision. Untrusted PR code
  must not run on persistent self-hosted runners.
