# Company implementation owner work packets and follow-up

After a company implementation portfolio has been computed, coordinators
can issue purpose-limited packets to exact selected action owners. An
owner returns reviewed status declarations and independently retained
evidence references. This connects the implementation worklist to the
people responsible for investigating, revising and evaluating the
company's AI workflows. It is not a new task execution system.

## Issue a selected owner packet

Open **Coordinate selected implementation owners** in the company
portfolio role after recomputing the current exact portfolio report.
Select an owner and one or more exact assignments for that owner.
Enter an opaque coordinator label, independent packet review digest,
and declared issued UTC minute at or after the portfolio review minute.
Explicitly freeze and download the selected packet. Retain the exact
packet and independently retained digest.

The packet includes the exact selected action, owner, desired package,
project return and implementation review lineage, the case denominator,
reported reasons, historical risk count, due declaration and required
separate reviews. Other assignments, original case IDs, raw observation
events, instructions and source records are omitted. The packet
remains sensitive company information.

The action identity is a deterministic digest of the frozen scope,
project, exact skill version, original project return, implementation
review, roster, action, declared owner, action review record and due
minute. It does not depend on unrelated portfolio rows or on the later
review minute. A later project return or owner action change produces a
different action identity.

## Retain a selected owner return

Select **Assigned implementation review owner** in the prospective
implementation workbench. Load the independently pinned original
packet. This role selection does not verify account permissions or
actual identity. Work through company-approved tools and retain evidence
in their original locations. The owner panel does not execute AI,
contact a source or write an external task.

Select the actions being returned, and declare one of:

- not started;
- in progress;
- blocked;
- review submitted;
- declined.

For each selected action, enter its declared UTC status minute and
independent status-review digest. Blocked and declined status require
a reviewed blocker code. A submitted review requires at least one
independently retained evidence digest; a digest alone does not verify
the original evidence. Optional next review due minutes must not
precede the declared status. Select a bounded distinct inventory of
evidence digests only. Never include credentials, raw records or private
instructions in the return.

Enter the independent overall owner-return review digest and declared
return UTC minute. Explicitly freeze and download the minimized
status return. Actions omitted from a partial return remain missing;
the returned status population does not silently cover them.

## Reconcile owner history

The coordinator initializes a new empty owner status history or
restores the independently pinned exact retained history. The owner
history is separate from the portfolio project-return ledger and
shares its exact frozen campaign scope.

Load the original issued packet and the original independently pinned
owner return. The central reviewer reconstructs the exact historical
portfolio ledger prefix and report from which the packet was issued.
A self-resealed packet from a different history is not accepted. The
recipient-side shape validation alone is not sufficient.

Declare a coordinator received UTC minute at or after the owner return.
Explicitly retain the selected statuses, including the displayed prior
exact return pins. Each returned action supersedes only its own latest
status. Duplicate returns, stale supersession pins, older declared
status times and non-increasing receipt times are refused. Partial
updates do not erase other actions. The complete bounded original
history remains exportable. Restoration may extend, but not shorten,
reorder or rewrite current retained history.

The owner history can remain valid when new project returns extend the
same exact portfolio history. If the campaign scope changes, start a
new reviewed history; preserve the old files independently. Retain
the original scope and both histories. All files are bounded by the
local JSON reader and digest budgets; use a new reviewed campaign
rather than truncating an oversized history.

## Review current and historical actions

Recompute the current portfolio at a declared UTC minute no earlier
than every received owner return, then explicitly recompute the
complete owner follow-up report. This shows every frozen assignment,
including unassigned and awaiting-return actions, and separately
lists historical noncurrent returned actions.

A project return that supersedes a skill's earlier review changes
its action identity. A prior owner status can be retained as historical
evidence even if it arrives late, but cannot satisfy the new action.
An unchanged assignment retains its exact owner status across unrelated
project updates. All previous statuses remain in the history.

A review-submitted status means that the owner declares a review has
been submitted. It triggers a requirement for a fresh separate project
review. It does not resolve a blocker, change the implementation stage,
grant permission, or verify work completion. Use the existing exact
project case/source evaluation workflow and export a superseding
project return when the independent review is complete.

No live scheduling, task assignment, source-system write, provider
execution or automatic approval is performed. Declared owner identity,
chronology, evidence truth, business outcomes and actual company
approval remain independently unverified.

## Regression

~~~sh
node --test tests/js/implementation_delivery_skill_portfolio.test.mjs \
  tests/js/implementation_delivery_skill_portfolio_owner.test.mjs
python -m pytest -q tests/test_implementation_delivery_routes.py
~~~

The production browser fixture also exercises an actual role packet
export, submitted owner status return, central reconciliation and
preserved underlying project blocker. The synthetic fixture is not a
claim of customer outcomes or actual task completion.
