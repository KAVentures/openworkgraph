"""Local evidence routes that cannot enforce a partial saved-history grant."""

FULL_HISTORY_PATHS = frozenset({
    "/v1/events", "/v1/context-events", "/v1/operational-events",
})
RANGELESS_HISTORICAL_PREFIXES = (
    "/v1/procedural-memory", "/v1/run-memory", "/v1/playbooks/local",
    "/v1/playbooks/export", "/v1/task-context",
)
SESSION_PREFIXES = (
    "/v1/sessions/", "/v1/context-sessions/", "/v1/operational-sessions/",
)
SCOPED_HISTORY_DEFAULTS = {
    "/v1/tasks": "current", "/v1/summary": "all", "/v1/operational-summary": "all",
    "/v1/semantic-activity": "current", "/v1/operational-semantic-activity": "current",
    "/v1/work-profile": "current", "/v1/patterns": "current",
}


def requires_full_history(path: str) -> bool:
    return path in FULL_HISTORY_PATHS or path.startswith(RANGELESS_HISTORICAL_PREFIXES + SESSION_PREFIXES)
