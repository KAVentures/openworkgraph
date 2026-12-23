# Private investigation planning

The mixed human review records explicit dispositions over every original
returned proposal. The investigation plan accepts proposed tasks only for
proposals explicitly marked investigate, and keeps pending, declined,
need-more-context, and unplanned investigate proposals visible.

A task is a human-authored bounded investigation. It declares its original
proposal ordinals, local owner and independent reviewer labels, dependencies,
calendar due date, offline mode, expected evidence artifacts, numeric
acceptance criteria, and explicit stop conditions.

Supported modes are local read-only review, isolated synthetic replay, and
offline shadow evaluation. Numeric criteria use integer counts, milliseconds,
bytes or basis points, with at-most, at-least or equal comparisons and a
declared test or observation artifact. No free-text condition is executed.

Dependencies are checked for unknown tasks, cycles, duplicate aliases and
inconsistent due-date order. Topological ordering is deterministic. A plan
may intentionally leave eligible proposals unplanned; that coverage remains
explicit. Neither task planning nor distinct human labels authenticate
identities or approve implementation, provider invocation, production
access or any original business action.
