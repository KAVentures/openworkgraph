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
