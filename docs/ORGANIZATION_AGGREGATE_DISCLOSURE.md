# Organization aggregate disclosure minimum

Administrators can raise the minimum distinct contributing actor count for
the existing organization and team aggregate workflow reports by setting
`aggregate_min_contributors` in the Gateway admin console's Policy section, or in the organization
policy via `PUT /v1/admin/policy/{organization_id}`. The endpoint replaces the policy:
read the existing policy and preserve unrelated settings. The value is an
integer from 3 to 1000; omission retains the legacy default of 3.

The effective minimum is the maximum of the organization policy and the
existing report minimum, including the human-access deployment setting
`OWG_GATEWAY_AGGREGATE_MIN_ACTORS` and any stronger authorized request.
Organization manager insights, administrator team patterns and coverage,
and human aggregate patterns, team patterns and coverage use this floor.
The human enterprise Gateway applies its human-access minimum (default 5)
to these admin routes even when OIDC sign-in is disabled. A standalone
enterprise Gateway without human access retains the legacy minimum of 3.
Both honor a higher deployment setting at startup, including when a caller
injects lower human-access settings. The organization policy is read on each
request. The manager insights HTTP endpoint uses a fixed 25,000-row source
limit. It ignores the former event_limit query parameter so a caller cannot
move the boundary one event at a time and compare the results.

A minimum above 100 is no longer silently reduced to 100 in motif/coverage
reports. Existing role and tenant checks remain unchanged.

This is suppression of small aggregate cells, not anonymization or
differential privacy. Contributor identifiers are not necessarily verified
people. Repeated queries, policy changes, overlapping groups, source limits
and other authorized data access can enable inference. This setting does
not change raw evidence access, historical retention, collection permissions,
or data already returned. No production policy is changed by introducing this code.

## Derived counts and stricter requests

Team coverage publishes a share and a coverage label only when contributors
and noncontributors each meet the effective minimum. Otherwise the label is
`suppressed`, and the share, contributor counts and below-minimum flag are
null. This includes zero and unanimous participation. The same rule applies
to the coverage summary inside team patterns. Regular contributor counts
also require enough regular and occasional contributors separately. These
rules protect the coverage fields. Other authorized reports may still show
a workflow shared by enough people.

The human organization patterns endpoint accepts a stricter `min_actors`.
It rounds that request up to the next whole actor-count bucket when the
requested threshold would split a bucket. For example, with a policy floor
of three, requests for four and five both require five. Requests for six
through eight require eight. The response and audit log give the effective
minimum. A policy floor itself is never rounded down. This prevents varying
the query threshold alone from revealing a count within a rounded bucket.
