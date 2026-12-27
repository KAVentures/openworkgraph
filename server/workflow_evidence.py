from __future__ import annotations

"""Evidence-first bundles for teaching an external AI how observed work happened.

The bundle is deliberately descriptive. It does not create a skill, decide what a
workflow means, or turn repeated behavior into policy/permission. Canonical event
evidence remains the source of truth; support-counted structural summaries are
only indexes over explicitly selected executions.
"""

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import math
import statistics
from typing import Any, Iterable

from . import analytics
from shared.agent_workflow_map import build_agent_workflow_map
from shared.exception_hint import looks_exceptional
from shared.local_proposal_source import require_clean_proposal_source
from .procedural_memory import derive_executions, load_recent_evidence, newest_stored_row, _surface_key
from .execution_foreground_coverage import build_foreground_coverage
from .work_profile import _canonical_surface
from .repeated_passages import MEANING, repeated_passages
from .workflow_candidates import cluster_runs
from .record_evidence import record_linked_activity
from .record_case_lanes import record_case_lanes
from .label_topic_links import label_topic_work_items
from .work_item_links import linked_work_items

FORMAT = "openworkgraph.workflow-evidence.v1"
LOW_SPECIFICITY_QUALITY_FLOOR = 0.45
MAX_SOURCE_EVENTS = 100_000
MAX_RUNS = 25
MAX_EVENTS_PER_RUN = 160
MAX_EXECUTION_IDS = 25
MAX_STEPS_RETURNED = 80
HIGH_SUPPORT_FRACTION = 0.60


class WorkflowEvidenceError(ValueError):
    pass


def _ts(value: Any) -> float | None:
    try:
        return datetime.fromisoformat(str(value or "").replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def _median(values: Iterable[float]) -> float:
    rows = [float(value) for value in values]
    return round(float(statistics.median(rows)), 3) if rows else 0.0


def _event_ref(event_id: Any) -> str:
    raw = str(event_id or "unknown")
    return "event:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _parse_execution_ids(value: str | Iterable[str] | None) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        candidates = value.split(",")
    else:
        candidates = list(value)
    result: list[str] = []
    for item in candidates:
        token = str(item or "").strip().lower()
        if not token:
            continue
        if not token.startswith("execution:") or len(token) != len("execution:") + 16:
            raise WorkflowEvidenceError("execution_ids must be opaque OpenWorkGraph execution IDs")
        if token not in result:
            result.append(token)
        if len(result) > MAX_EXECUTION_IDS:
            raise WorkflowEvidenceError(f"at most {MAX_EXECUTION_IDS} execution IDs may be selected")
    return result


def _load(*, limit: int, since: str | None, until: str | None, exact_window: bool = False,
          stored_through: int | None = None) -> list[dict[str, Any]]:
    bounded = max(1, min(int(limit), MAX_SOURCE_EVENTS))
    for name, value in (("since", since), ("until", until)):
        if value and _ts(value) is None:
            raise WorkflowEvidenceError(f"{name} must be an ISO-8601 timestamp")
    if since and until and _ts(since) >= _ts(until):
        raise WorkflowEvidenceError("until must be after since")
    if exact_window:
        return load_recent_evidence(limit=bounded, since=since, until=until, exact_window=True, stored_through=stored_through)
    return load_recent_evidence(limit=bounded, since=since, until=until)


def _public_execution(execution: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "execution_id", "actor_kind", "family_key", "family_basis", "started_at", "ended_at",
        "duration_seconds", "outcome_status", "outcome_basis",
        "intermediate_failure_count", "later_successful_tool_call_observed",
        "recovered_failure_observed", "recovery_is_run_success",
        "last_tool_status", "last_observed_event_is_successful_tool_call",
        "observed_end_state",
        "steps", "observation_level",
        "evidence_refs", "evidence_window", "delivery_outcome", "workspace_ref",
    )
    result = {key: execution.get(key) for key in keys if execution.get(key) not in (None, "", [], {})}
    result.update({"derived": True, "authoritative": False, "needs_review": True})
    return result


def _select_executions(
    executions: list[dict[str, Any]],
    *,
    family_key: str,
    execution_ids: list[str],
    max_runs: int,
    exclude_execution_ids: frozenset[str] = frozenset(),
) -> list[dict[str, Any]]:
    bounded = max(1, min(int(max_runs), MAX_RUNS))
    if execution_ids:
        by_id = {str(item.get("execution_id") or "").lower(): item for item in executions}
        missing = [value for value in execution_ids if value not in by_id]
        if missing:
            raise WorkflowEvidenceError("One or more selected executions are unavailable in this bounded permitted evidence window. Pass since/until from the selected examples; narrow the window if the source limit was reached.")
        return [by_id[value] for value in execution_ids][:bounded]
    key = str(family_key or "").strip().lower()
    if not key:
        raise WorkflowEvidenceError("family_key or execution_ids is required")
    matched = [item for item in executions if str(item.get("family_key") or "").lower() == key]
    if not matched:
        raise WorkflowEvidenceError("workflow family was not found in the permitted evidence range")
    remaining = [item for item in matched if str(item.get("execution_id") or "").lower() not in exclude_execution_ids]
    if not remaining:
        raise WorkflowEvidenceError("every run of this workflow family in the permitted range was excluded")
    return _variant_covering(remaining, bounded)


def _step_variant(execution: dict[str, Any]) -> tuple[str, ...]:
    return tuple(str(step) for step in execution.get("steps") or [])


def _variant_covering(matched: list[dict[str, Any]], bounded: int) -> list[dict[str, Any]]:
    """Bounded runs that keep at least one run of every observed step variant where possible.

    Taking only the first runs can drop every exception. When the family is larger than
    the bound, one run per distinct step sequence is taken first (most common variant
    first, then rarer ones by first occurrence), then the longest-running run, and the rest
    is filled in observed order.
    Output keeps the observed order.
    """
    if len(matched) <= bounded:
        return matched
    counts: dict[tuple[str, ...], int] = {}
    first: dict[tuple[str, ...], int] = {}
    for index, item in enumerate(matched):
        variant = _step_variant(item)
        counts[variant] = counts.get(variant, 0) + 1
        first.setdefault(variant, index)
    order = sorted(first, key=lambda v: (-counts[v], first[v]))
    chosen = {first[order[0]]}
    for variant in sorted(order[1:], key=lambda v: first[v]):
        if len(chosen) >= bounded:
            break
        chosen.add(first[variant])
    # Same steps but far longer than usual is the other common shape of an exception.
    longest = max(range(len(matched)), key=lambda index: (_run_seconds(matched[index]), -index))
    if len(chosen) < bounded and _run_seconds(matched[longest]) > 0:
        chosen.add(longest)
    for index in range(len(matched)):
        if len(chosen) >= bounded:
            break
        chosen.add(index)
    return [matched[index] for index in sorted(chosen)]


def _run_seconds(execution: dict[str, Any]) -> float:
    start, end = _ts(execution.get("started_at")), _ts(execution.get("ended_at"))
    return max(0.0, end - start) if start is not None and end is not None else 0.0


def _family_coverage(executions: list[dict[str, Any]], family_key: str,
                     selected: list[dict[str, Any]]) -> dict[str, Any]:
    key = str(family_key or "").strip().lower()
    matched = [item for item in executions if str(item.get("family_key") or "").lower() == key]
    variants = {_step_variant(item) for item in matched}
    included = {_step_variant(item) for item in selected}
    return {"family_run_count": len(matched), "family_step_variant_count": len(variants),
            "step_variants_included": len(variants & included),
            "longest_family_run_included": bool(matched) and max(map(_run_seconds, matched)) <= max(map(_run_seconds, selected), default=0.0),
            "selection_strategy": "every_step_variant_then_longest_run_then_observed_order" if len(matched) > len(selected)
            else "all_family_runs"}


def _event_matches_execution(event: dict[str, Any], execution: dict[str, Any]) -> bool:
    when = _ts(event.get("observed_at"))
    start = _ts(execution.get("started_at"))
    end = _ts(execution.get("ended_at"))
    if when is None or start is None or end is None or when < start - 0.001 or when > end + 0.001:
        return False
    sessions = {str(value or "") for value in execution.get("_session_ids") or [] if str(value or "")}
    if sessions and str(event.get("session_id") or "") not in sessions:
        return False
    if execution.get("actor_kind") != "agent":
        return True
    material = str(execution.get("_run_material") or "")
    try:
        _prefix, actor, native_run = material.split("|", 2)
    except ValueError:
        return True
    if actor and str(event.get("actor_id") or "") != actor:
        return False
    meta = event.get("metadata") if isinstance(event.get("metadata"), dict) else {}
    trace = meta.get("trace") if isinstance(meta.get("trace"), dict) else {}
    event_run = str(trace.get("run_id") or trace.get("trace_id") or event.get("session_id") or "")
    return not native_run or event_run == native_run


def _events_for_execution(
    raw_events: list[dict[str, Any]], execution: dict[str, Any]
) -> list[dict[str, Any]]:
    result = [event for event in raw_events if _event_matches_execution(event, execution)]
    result.sort(key=lambda event: str(event.get("observed_at") or ""))
    return result


def _resource_surface(reference: dict[str, Any]) -> str:
    provider = str(reference.get("provider") or "").strip().lower()
    kind = str(reference.get("resource_kind") or "").strip().lower()
    if provider == "chatgpt":
        return "ChatGPT"
    if provider == "claude":
        return "Claude"
    if provider == "gmail":
        return "Gmail"
    if provider == "salesforce":
        return "Salesforce"
    if provider == "github":
        return "GitHub"
    if provider == "jira":
        return "Jira"
    if provider == "linear":
        return "Linear"
    if provider == "hubspot":
        return "HubSpot"
    if provider == "zendesk":
        return "Zendesk"
    if provider == "servicenow":
        return "ServiceNow"
    if provider == "notion":
        return "Notion"
    if provider == "asana":
        return "Asana"
    if provider == "outlook":
        return "Outlook"
    if provider == "slack":
        return "Slack"
    if provider == "teams":
        return "Microsoft Teams"
    if provider == "sharepoint":
        return "SharePoint"
    if provider == "onedrive":
        return "OneDrive"
    if provider == "confluence":
        return "Confluence"
    if provider in {"figma", "trello", "freshdesk", "pipedrive"}:
        return provider.capitalize()
    if provider in {"gitlab", "azure_devops", "clickup", "monday"}:
        return {"gitlab": "GitLab", "azure_devops": "Azure DevOps", "clickup": "ClickUp", "monday": "monday.com"}[provider]
    if provider == "google_drive":
        if kind == "spreadsheet":
            return "Google Sheets"
        if kind == "document":
            return "Google Docs"
        if kind == "presentation":
            return "Google Slides"
        return "Google Drive"
    return ""


def _surface_for_event(event: dict[str, Any]) -> str:
    meta = event.get("metadata") if isinstance(event.get("metadata"), dict) else {}
    reference = meta.get("resource_reference") if isinstance(meta.get("resource_reference"), dict) else {}
    known = _resource_surface(reference)
    if known:
        return known
    event_type = str(event.get("event_type") or "")
    if event_type.startswith(("browser_", "screen_")):
        try:
            surface = str(analytics._semantic_surface(event) or "").strip()
            if surface:
                return _canonical_surface(surface)
        except Exception:
            pass
    title = str(event.get("window_title") or "").strip()
    app = str(event.get("app") or "Unknown").strip() or "Unknown"
    if title:
        mapped = _canonical_surface(title)
        if mapped != title or any(needle in title.lower() for needle in (
            "gmail", "salesforce", "google sheets", "google docs", "github", "jira", "linear", "slack",
        )):
            return mapped
    return _canonical_surface(app)


def _step_statistics(selected: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    total = len(selected)
    stats: dict[str, dict[str, Any]] = {}
    transitions: dict[tuple[str, str], dict[str, Any]] = {}
    for execution in selected:
        execution_id = str(execution.get("execution_id") or "")
        steps = [str(step) for step in execution.get("steps") or [] if str(step)]
        first_position: dict[str, int] = {}
        for index, step in enumerate(steps):
            first_position.setdefault(step, index)
        for step, position in first_position.items():
            slot = stats.setdefault(step, {"positions": [], "execution_ids": []})
            slot["positions"].append(position)
            slot["execution_ids"].append(execution_id)
        seen_transitions: set[tuple[str, str]] = set()
        for left, right in zip(steps, steps[1:]):
            pair = (left, right)
            if pair in seen_transitions:
                continue
            seen_transitions.add(pair)
            slot = transitions.setdefault(pair, {"execution_ids": []})
            slot["execution_ids"].append(execution_id)

    step_rows: list[dict[str, Any]] = []
    for step, slot in stats.items():
        support = len(slot["execution_ids"])
        step_rows.append({
            "step": step,
            "support_runs": support,
            "runs_total": total,
            "support_fraction": round(support / total, 4) if total else 0.0,
            "median_zero_based_position": _median(slot["positions"]),
            "supporting_execution_ids": slot["execution_ids"][:10],
            "interpretation": "structural step observed in these runs; position is descriptive, not a required order",
        })
    step_rows.sort(key=lambda row: (-int(row["support_runs"]), float(row["median_zero_based_position"]), str(row["step"])))

    transition_rows: list[dict[str, Any]] = []
    for (left, right), slot in transitions.items():
        support = len(slot["execution_ids"])
        transition_rows.append({
            "from_step": left,
            "to_step": right,
            "support_runs": support,
            "runs_total": total,
            "support_fraction": round(support / total, 4) if total else 0.0,
            "supporting_execution_ids": slot["execution_ids"][:10],
            "interpretation": "adjacent structural transition observed; not a prescribed transition",
        })
    transition_rows.sort(key=lambda row: (-int(row["support_runs"]), str(row["from_step"]), str(row["to_step"])))
    return step_rows, transition_rows


def _clipboard_marker(event: dict[str, Any]) -> tuple[float, str, str] | None:
    meta = event.get("metadata") if isinstance(event.get("metadata"), dict) else {}
    transfer = str(meta.get("clipboard_transfer_id") or "").strip()
    action = str(meta.get("action") or "").strip().casefold()
    if not action and str(event.get("event_type") or "").startswith("clipboard_"):
        action = str(event["event_type"]).split("clipboard_", 1)[1].casefold()
    if not transfer or action not in {"copy", "cut", "paste"}:
        return None
    at = _ts(event.get("observed_at"))
    if at is None or not math.isfinite(at):
        return None
    return at, transfer, action


def _directional_clipboard_pairs(events: Iterable[dict[str, Any]]) -> Iterable[
    tuple[dict[str, Any], dict[str, Any]]
]:
    """Link a paste only to a preceding unambiguous copy/cut in its capture scope.

    A reused token must not associate an earlier paste with a later copy.
    Equal timestamps do not establish direction. Session identity is required;
    actor/device differences never join. Legacy missing actor/device values
    remain separate from known values. This does not verify case membership.
    """
    from itertools import groupby
    by_scope: dict[tuple[str, str, str, str], list[tuple[float, str, dict[str, Any]]]] = defaultdict(list)
    for event in events:
        marker = _clipboard_marker(event)
        session = str(event.get("session_id") or "")
        if marker is None or not session:
            continue
        at, token, action = marker
        scope = (session, str(event.get("device_id") or ""), str(event.get("actor_id") or ""), token)
        by_scope[scope].append((at, action, event))
    for rows in by_scope.values():
        rows.sort(key=lambda row: row[0])
        source = None
        for _at, batch in groupby(rows, key=lambda row: row[0]):
            same_time = list(batch)
            sources = [event for _, action, event in same_time if action in {"copy", "cut"}]
            if sources:
                # A paste at the same instant as a new source has unknown
                # ordering, including relative to an earlier source.
                source = sources[0] if len(sources) == 1 else None
                continue
            if source is not None:
                for _, action, event in same_time:
                    if action == "paste":
                        yield source, event


def _rank_clipboard_evidence(
    raw_events: list[dict[str, Any]],
    projected_runs: list[dict[str, Any]],
) -> None:
    """Only directional, scoped cross-app clipboard pairs contribute to rank."""
    by_session: dict[str, list[tuple[float, dict[str, Any]]]] = defaultdict(list)
    for event in raw_events:
        marker = _clipboard_marker(event)
        sid = str(event.get("session_id") or "")
        if marker is not None and sid:
            by_session[sid].append((marker[0], event))
    timestamps: dict[str, list[float]] = {}
    for sid, events in by_session.items():
        events.sort(key=lambda item: item[0])
        timestamps[sid] = [item[0] for item in events]
    for run in projected_runs:
        run["cross_surface_clipboard_observed"] = False
        start, end = _ts(run.get("started_at")), _ts(run.get("ended_at"))
        if start is None or end is None:
            continue
        scoped = []
        for sid in dict.fromkeys(str(value) for value in run.get("_session_ids") or []):
            events, stamps = by_session.get(sid, []), timestamps.get(sid, [])
            scoped.extend(event for _, event in events[
                bisect_left(stamps, start - 0.001):bisect_right(stamps, end + 0.001)
            ])
        run["cross_surface_clipboard_observed"] = any(
            _surface_for_event(source) != _surface_for_event(paste)
            for source, paste in _directional_clipboard_pairs(scoped)
        )


def _candidate_runs(
    raw_events: list[dict[str, Any]],
    executions: list[dict[str, Any]],
    *, partition_host_switches: bool = False, partition_idle_gaps: bool = False,
    _task_data: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Overlay the one privacy-safe readable projection onto structural runs."""
    readable_by_id: dict[str, list[str]] = {}
    try:
        from .procedural_feedback import _human_runs
        for run in (
            _human_runs(raw_events, split_human_hosts=partition_host_switches,
                        split_human_idle=partition_idle_gaps, _task_data=_task_data)
            if (partition_host_switches or partition_idle_gaps)
            else _human_runs(raw_events, _task_data=_task_data)
        ):
            execution_id = str(run.get("execution_id") or "")
            if execution_id:
                readable_by_id[execution_id] = [
                    str(step) for step in (run.get("_comparison_semantic_steps") or []) if str(step)
                ]
    except Exception:
        # Discovery must remain available even when the optional readable
        # human projection cannot be built.
        readable_by_id = {}

    try:
        from .agent_execution_traces import agent_execution_traces
        agent_traces = agent_execution_traces(
            raw_events,
            limit=max(1, min(len(executions), 100)),
            max_events_per_execution=200,
        ).get("executions") or []
        for trace in agent_traces:
            execution_id = str(trace.get("execution_id") or "")
            steps = [str(step) for step in (trace.get("structural_steps") or []) if str(step)]
            if execution_id and steps:
                # agent_execution_traces uses the centralized readable,
                # privacy-safe tool label projection (Read/Grep/Edit/Bash, etc.).
                readable_by_id[execution_id] = steps
    except Exception:
        pass

    # Structural keys must be labelled by the surface which *created* them,
    # not by whichever website happened to be open in a generic Chrome window.
    from shared.core.normalizer import PRODUCT_SURFACES
    from .procedural_memory import _surface_key
    fixed = {
        **PRODUCT_SURFACES,
        "chrome": "Browser", "google chrome": "Browser", "browser": "Browser",
        "safari": "Browser", "edge": "Browser", "microsoft edge": "Browser",
        "firefox": "Browser", "claude": "Claude", "chatgpt": "ChatGPT",
        "gmail": "Gmail", "github": "GitHub", "slack": "Slack",
        "openworkgraph": "OpenWorkGraph", "terminal": "Terminal",
        "google docs": "Google Docs", "google sheets": "Google Sheets",
        "google drive": "Google Drive", "jira": "Jira", "linear": "Linear",
        "zendesk": "Zendesk", "shopify": "Shopify",
        "netsuite": "NetSuite", "oracle netsuite": "NetSuite",
        "stripe": "Stripe", "fortnox": "Fortnox", "orderadmin": "OrderAdmin",
    }
    fixed_hosts = {
        "claude.ai": "Claude", "chatgpt.com": "ChatGPT",
        "mail.google.com": "Gmail", "github.com": "GitHub",
        "drive.google.com": "Google Drive", "docs.google.com": "Google Docs",
    }
    business_hosts = (
        ("zendesk.com", "Zendesk"),
        ("shopify.com", "Shopify"),
        ("myshopify.com", "Shopify"),
        ("netsuite.com", "NetSuite"),
        ("stripe.com", "Stripe"),
        ("fortnox.se", "Fortnox"),
    )
    label_candidates: dict[str, set[str]] = defaultdict(set)
    for event in raw_events:
        etype = str(event.get("event_type") or "")
        if etype.startswith(("browser_", "screen_")):
            try:
                source = str(analytics._semantic_surface(event) or "")
            except Exception:
                source = str(event.get("app") or "")
        else:
            source = str(event.get("app") or "")
        if not source:
            continue
        source_name = source.casefold().strip()
        # Host labels are valid only when the structural source *is* that host.
        # A browser app's visited page must never relabel surface:chrome.
        label = fixed.get(source_name) or fixed_hosts.get(source_name)
        if not label:
            # Domain boundaries, never a title substring: avoid treating a
            # lookalike site (for example evilzendesk.com) as a trusted app.
            for domain, name in business_hosts:
                if source_name == domain or source_name.endswith("." + domain):
                    label = name
                    break
        label_candidates[_surface_key(source)].add(label or "Other surface (redacted)")
    known_labels = {
        key: next(iter(values)) if len(values) == 1 else "Other surface (redacted)"
        for key, values in label_candidates.items()
    }
    for browser in ("chrome", "google chrome", "browser", "safari",
                    "firefox", "microsoft edge", "edge"):
        known_labels[_surface_key(browser)] = "Browser"

    # Unknown captured surfaces must remain *different* in workflow views,
    # even where policy does not permit displaying the underlying app/hostname.
    # Numbering is scoped to this response; don't reveal an unsalted hash or
    # an arbitrary user/customer string in a shared Gateway projection.
    unknown_steps = sorted({
        str(step)
        for execution in executions
        for step in (execution.get("steps") or [])
        if str(step).startswith("surface:")
        # Only label a surface that is actually supported by permitted raw
        # evidence. An orphan/stale structural key is not proof of an observed
        # app and must retain the older redacted fallback.
        and str(step) in label_candidates
        and known_labels.get(str(step), "Other surface (redacted)") == "Other surface (redacted)"
    })
    for index, step in enumerate(unknown_steps, 1):
        known_labels[step] = f"Work surface {index}"

    projected: list[dict[str, Any]] = []
    for execution in executions:
        item = dict(execution)
        item["structural_steps"] = [
            str(step) for step in (execution.get("_comparison_steps") or execution.get("steps") or []) if str(step)
        ]
        item["surface_labels"] = {
            step: known_labels.get(step, "Other surface (redacted)")
            for step in item["structural_steps"] if step.startswith("surface:")
        }
        readable = readable_by_id.get(str(execution.get("execution_id") or ""))
        if readable:
            item["semantic_steps"] = readable
        projected.append(item)
    return projected


def _structural_clusters(
    executions: list[dict[str, Any]],
    *,
    min_runs: int = 1,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Compatibility wrapper around the shared tolerant candidate projection."""
    projected = []
    for execution in executions:
        item = dict(execution)
        item.setdefault("structural_steps", list(execution.get("steps") or []))
        item.setdefault("semantic_steps", list(execution.get("steps") or []))
        projected.append(item)
    return cluster_runs(
        projected,
        min_runs=min_runs,
        structural_key="structural_steps",
        readable_key="semantic_steps",
        limit=limit,
    )

def _observed_variations(step_rows: list[dict[str, Any]], total_runs: int) -> list[dict[str, Any]]:
    if total_runs <= 1:
        return []
    rows: list[dict[str, Any]] = []
    for row in step_rows:
        support = int(row.get("support_runs") or 0)
        if support <= 0 or support >= total_runs:
            continue
        rows.append({
            **row,
            "absent_in_runs": total_runs - support,
            "variation_only": True,
            "interpretation": "observed in some selected runs and absent in others; absence is descriptive and may reflect a true variant, missing capture, or noise",
        })
    return rows[:MAX_STEPS_RETURNED]


def _resource_types(per_run_events: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    support: Counter[tuple[str, str]] = Counter()
    occurrences: Counter[tuple[str, str]] = Counter()
    examples: dict[tuple[str, str], list[str]] = defaultdict(list)
    for execution_id, events in per_run_events.items():
        seen: set[tuple[str, str]] = set()
        for event in events:
            meta = event.get("metadata") if isinstance(event.get("metadata"), dict) else {}
            ref = meta.get("resource_reference") if isinstance(meta.get("resource_reference"), dict) else {}
            provider = str(ref.get("provider") or "").strip().lower()
            kind = str(ref.get("resource_kind") or "").strip().lower()
            if not provider or not kind:
                continue
            key = (provider, kind)
            occurrences[key] += 1
            seen.add(key)
            if len(examples[key]) < 8:
                examples[key].append(_event_ref(event.get("event_id")))
        for key in seen:
            support[key] += 1
    total = len(per_run_events)
    rows = [{
        "provider": provider,
        "resource_type": kind,
        "support_runs": support[(provider, kind)],
        "runs_total": total,
        "support_fraction": round(support[(provider, kind)] / total, 4) if total else 0.0,
        "observed_event_count": occurrences[(provider, kind)],
        "example_event_refs": examples[(provider, kind)],
        "locator_or_name_in_summary": False,
    } for provider, kind in support]
    rows.sort(key=lambda row: (-int(row["support_runs"]), str(row["provider"]), str(row["resource_type"])))
    return rows


def _case_reference_coverage(per_run_events: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Which selected runs carry no exact resource reference, so a missing case link is surfaced, not guessed."""
    missing = sorted(
        execution_id for execution_id, events in per_run_events.items()
        if not any(isinstance((e.get("metadata") or {}).get("resource_reference"), dict)
                   and (e["metadata"]["resource_reference"].get("resource_ref")
                        or e["metadata"]["resource_reference"].get("provider"))
                   for e in events if isinstance(e.get("metadata"), dict))
    )
    return {"runs_total": len(per_run_events), "runs_with_resource_reference": len(per_run_events) - len(missing),
            "execution_ids_without_resource_reference": missing[:50],
            "missing_reference_means_no_case": False}


def _clipboard_transfers(per_run_events: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    for execution_id, events in per_run_events.items():
        seen_pairs: set[tuple[str, str]] = set()
        for source, paste in _directional_clipboard_pairs(events):
            pair = (_surface_for_event(source), _surface_for_event(paste))
            slot = grouped.setdefault(pair, {
                "occurrences": 0,
                "execution_ids": [],
                "example_event_refs": [],
            })
            slot["occurrences"] += 1
            if len(slot["example_event_refs"]) < 8:
                slot["example_event_refs"].extend([
                    _event_ref(source.get("event_id")), _event_ref(paste.get("event_id")),
                ])
                slot["example_event_refs"] = list(dict.fromkeys(slot["example_event_refs"]))[:8]
            seen_pairs.add(pair)
        for pair in seen_pairs:
            if execution_id not in grouped[pair]["execution_ids"]:
                grouped[pair]["execution_ids"].append(execution_id)
    total = len(per_run_events)
    rows: list[dict[str, Any]] = []
    for (source, destination), slot in grouped.items():
        support = len(slot["execution_ids"])
        rows.append({
            "source_surface": source,
            "destination_surface": destination,
            "support_runs": support,
            "runs_total": total,
            "support_fraction": round(support / total, 4) if total else 0.0,
            "observed_transfer_count": int(slot["occurrences"]),
            "cross_surface": source != destination,
            "supporting_execution_ids": slot["execution_ids"][:10],
            "example_event_refs": slot["example_event_refs"],
            "clipboard_contents_observed": False,
            "interpretation": "copy/cut-to-paste occurrence and linkage only; clipboard values were not captured",
        })
    rows.sort(key=lambda row: (-int(row["support_runs"]), -int(row["observed_transfer_count"]), str(row["source_surface"])))
    return rows


def _clipboard_by_destination(transfers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for row in transfers:
        destination = str(row.get("destination_surface") or "").strip()
        source = str(row.get("source_surface") or "").strip()
        if not destination:
            continue
        slot = grouped.setdefault(destination, {
            "destination_surface": destination,
            "observed_transfer_count": 0,
            "supporting_execution_ids": [],
            "sources": {},
        })
        slot["observed_transfer_count"] += int(row.get("observed_transfer_count") or 0)
        for execution_id in row.get("supporting_execution_ids") or []:
            value = str(execution_id or "")
            if value and value not in slot["supporting_execution_ids"]:
                slot["supporting_execution_ids"].append(value)
        source_slot = slot["sources"].setdefault(source or "Unknown", {
            "source_surface": source or "Unknown",
            "observed_transfer_count": 0,
            "supporting_execution_ids": [],
        })
        source_slot["observed_transfer_count"] += int(row.get("observed_transfer_count") or 0)
        for execution_id in row.get("supporting_execution_ids") or []:
            value = str(execution_id or "")
            if value and value not in source_slot["supporting_execution_ids"]:
                source_slot["supporting_execution_ids"].append(value)

    rows: list[dict[str, Any]] = []
    for destination, slot in grouped.items():
        sources = sorted(
            slot.pop("sources").values(),
            key=lambda item: (-int(item["observed_transfer_count"]), str(item["source_surface"])),
        )
        rows.append({
            **slot,
            "support_runs": len(slot["supporting_execution_ids"]),
            "source_breakdown": sources,
            "clipboard_contents_observed": False,
            "interpretation": (
                "workflow-scoped transfer aggregation by destination; exact source→destination "
                "pairs remain available in clipboard_transfers"
            ),
        })
    rows.sort(key=lambda row: (-int(row["observed_transfer_count"]), str(row["destination_surface"])))
    return rows


def _surface_timing(per_run_events: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    totals: dict[str, list[float]] = defaultdict(list)
    for events in per_run_events.values():
        by_surface: Counter[str] = Counter()
        for event in events:
            if str(event.get("event_type") or "") not in {"focus_span", "focus_period"}:
                continue
            seconds = max(0.0, float(event.get("duration_seconds") or 0.0))
            if seconds:
                by_surface[_surface_for_event(event)] += seconds
        for surface, seconds in by_surface.items():
            totals[surface].append(float(seconds))
    total_runs = len(per_run_events)
    rows = [{
        "surface": surface,
        "support_runs": len(values),
        "runs_total": total_runs,
        "support_fraction": round(len(values) / total_runs, 4) if total_runs else 0.0,
        "median_foreground_seconds_when_observed": _median(values),
        "total_foreground_seconds": round(sum(values), 3),
        "timing_basis": "observed focus-span foreground duration; not task difficulty or wasted time",
    } for surface, values in totals.items()]
    rows.sort(key=lambda row: (-float(row["median_foreground_seconds_when_observed"]), str(row["surface"])))
    return rows


def _canonical_event_projection(event: dict[str, Any]) -> dict[str, Any]:
    # Trajectory coordinates are stored apart from events (#634); summarize any legacy copy too.
    from .privacy_pipeline import summarize_pointer_trajectories
    event = summarize_pointer_trajectories(event)
    return {
        key: event.get(key)
        for key in (
            "event_id", "observed_at", "schema_version", "actor_id", "device_id", "sensor_id",
            "source", "app", "window_title", "event_type", "duration_seconds", "metadata",
        )
        if event.get(key) not in (None, "")
    } | {
        "event_ref": _event_ref(event.get("event_id")),
        "data_layer": "privacy_hardened_raw_rich_evidence",
        "untrusted_observed_data": True,
    }


def _exceptions_cut(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Point at the exception-like events beyond the excerpt; the end of a long run is where they tend to be."""
    found = [event for event in events if looks_exceptional(event)]
    if not found:
        return {}
    return {"exception_like_events_not_returned": len(found),
            "exception_like_events_not_returned_first": [
                {"event_id": event.get("event_id"), "observed_at": event.get("observed_at")} for event in found[:10]]}


def _evidence_excerpt(
    selected: list[dict[str, Any]],
    per_run_events: dict[str, list[dict[str, Any]]],
    *,
    max_events_per_run: int,
) -> list[dict[str, Any]]:
    cap = max(1, min(int(max_events_per_run), MAX_EVENTS_PER_RUN))
    rows: list[dict[str, Any]] = []
    for execution in selected:
        execution_id = str(execution.get("execution_id") or "")
        events = per_run_events.get(execution_id, [])
        projected = [_canonical_event_projection(event) for event in events[:cap]]
        sessions = [str(v) for v in execution.get("_session_ids") or [] if str(v)]
        drilldown = {
            "tool": "get_workflow_trace",
            "since": execution.get("started_at"),
            "until": execution.get("ended_at"),
            "omit_query": True,
            "limit": 100,
            "membership_is_inferred": execution.get("actor_kind") != "agent",
        }
        if len(sessions) == 1:
            drilldown["session_id"] = sessions[0]
        rows.append({
            "execution_id": execution_id,
            "trace_lookup": drilldown,
            "event_membership_basis": "native_agent_run" if execution.get("actor_kind") == "agent" else "inferred_time_and_session_window",
            "event_membership_verified": False,
            "nearby_events_may_be_unrelated": execution.get("actor_kind") != "agent",
            "observed_event_count": len(events),
            "returned_event_count": len(projected),
            "events_truncated": len(events) > len(projected),
            **_exceptions_cut(events[cap:]),
            "events": projected,
        })
    return rows


def _support_threshold(run_count: int) -> int:
    if run_count <= 1:
        return 1
    return max(2, int(math.ceil(run_count * HIGH_SUPPORT_FRACTION)))


def _drafting_request(selector: dict[str, Any]) -> str:
    if selector.get("execution_ids"):
        target = "execution_ids=" + ",".join(selector["execution_ids"])
    else:
        target = "family_key=" + str(selector.get("family_key") or "")
    return (
        "Use OpenWorkGraph get_workflow_evidence(" + target + ") as evidence to draft a reusable skill or procedure. "
        "Do not treat a repeated pattern, inferred family, or observed action as policy, permission, or business intent. "
        "Reconstruct the outcome from the canonical evidence, use support counts to distinguish stable observations from variations, "
        "and ask me about business rules the evidence cannot establish. Prefer direct authorized APIs/connectors/tools over imitating UI clicks "
        "when they can achieve the same outcome. Do not claim clipboard contents were observed. Before consequential save/send/financial/regulated "
        "actions, determine the appropriate approval or policy boundary instead of inferring authorization from repetition. Return a portable, "
        "agent-neutral draft first; adapt it to the current agent's skill format only after the procedure is clear."
    )


DERIVED_INDEX_SECTIONS = ("structural_alignment", "timing")


def build_workflow_evidence(
    *,
    family_key: str = "",
    execution_ids: str | Iterable[str] | None = None,
    since: str | None = None,
    until: str | None = None,
    source_event_limit: int = 25_000,
    max_runs: int = 12,
    max_events_per_run: int = 100,
    include_canonical_evidence: bool = True,
    partition_host_switches: bool = False,
    partition_idle_gaps: bool = False,
    omit_derived_indexes: bool = False,
    exclude_execution_ids: str | Iterable[str] | None = None,
    _raw_events: list[dict[str, Any]] | None = None,
    require_clean_source: bool = False,
    stored_through: int | None = None,
) -> dict[str, Any]:
    """Build the bundle. A proposal source (``require_clean_source``) is also fixed to the rows stored so far.

    A time bound cannot fix it: a window is stored when it ends but dated when it began, so rows keep arriving
    for a past period. ``provenance.stored_through`` names the last row, and the review reads up to it again.
    Rows deleted or changed since then still change the bundle.
    """
    ids = _parse_execution_ids(execution_ids)
    # Incremental retrieval: runs the client already received are skipped in a family selection.
    excluded = frozenset(_parse_execution_ids(exclude_execution_ids))
    if excluded and ids:
        raise WorkflowEvidenceError("exclude_execution_ids applies only to a family_key selection")
    if _raw_events is not None:
        raw = _raw_events
    elif require_clean_source:
        stored_through = newest_stored_row() if stored_through is None else int(stored_through)
        raw = _load(limit=source_event_limit, since=since, until=until, exact_window=True, stored_through=stored_through)
    else:
        raw = _load(limit=source_event_limit, since=since, until=until)
    if require_clean_source:
        # Refuse the entire selected source before reconstruction if an
        # observation crosses the exact query boundary or a deletion tombstone.
        require_clean_proposal_source(raw, since=since, until=until)
    executions = (derive_executions(raw, split_human_hosts=partition_host_switches,
                                   split_human_idle=partition_idle_gaps)
                  if (partition_host_switches or partition_idle_gaps)
                  else derive_executions(raw))
    selected = _select_executions(
        executions,
        family_key=family_key,
        execution_ids=ids,
        max_runs=max_runs,
        exclude_execution_ids=excluded,
    )
    per_run_events = {
        str(execution.get("execution_id") or ""): _events_for_execution(raw, execution)
        for execution in selected
    }
    steps, transitions = _step_statistics(selected)
    threshold = _support_threshold(len(selected))
    high_steps = [row for row in steps if int(row["support_runs"]) >= threshold][:MAX_STEPS_RETURNED]
    less_common = [row for row in steps if int(row["support_runs"]) < threshold][:MAX_STEPS_RETURNED]
    high_transitions = [row for row in transitions if int(row["support_runs"]) >= threshold][:MAX_STEPS_RETURNED]
    selected_candidates = _candidate_runs(raw, selected, partition_host_switches=partition_host_switches, partition_idle_gaps=partition_idle_gaps)
    surface_labels = {
        key: value for run in selected_candidates
        for key, value in (run.get("surface_labels") or {}).items()
    }
    sequence_variants = cluster_runs(
        selected_candidates,
        min_runs=1,
        structural_key="structural_steps",
        readable_key="semantic_steps",
        limit=MAX_RUNS,
    )
    observed_variations = _observed_variations(steps, len(selected))
    family_keys = sorted({str(execution.get("family_key") or "") for execution in selected if execution.get("family_key")})
    selector = {
        "selection_mode": "explicit_executions" if ids else "derived_family_candidate",
        "family_key": str(family_key or "").strip().lower() if not ids else None,
        "execution_ids": [str(execution.get("execution_id") or "") for execution in selected] if ids else [],
        "selected_execution_count": len(selected),
        "family_keys_present": family_keys,
        "family_selection_is_ground_truth": False,
    }
    if not ids:
        selector.update(_family_coverage(executions, family_key, selected))
        family_ids = {str(e.get("execution_id") or "").lower() for e in executions
                      if str(e.get("family_key") or "").lower() == str(family_key or "").strip().lower()}
        selector["excluded_execution_count"] = len(excluded & family_ids)
        selector["family_runs_not_yet_returned"] = max(0, len(family_ids - excluded) - len(selected))
    durations = [float(execution.get("duration_seconds") or 0.0) for execution in selected]
    bundle: dict[str, Any] = {
        "format": FORMAT,
        "purpose": "evidence_for_external_ai_skill_or_procedure_drafting",
        "selector": selector,
        "executions": [_public_execution(execution) for execution in selected],
        "structural_alignment": {
            "method": "per-run structural occurrence support plus median observed position; no semantic workflow meaning is inferred",
            "high_support_minimum_runs": threshold,
            "high_support_fraction_floor": HIGH_SUPPORT_FRACTION,
            "high_support_steps": high_steps,
            "less_common_observed_steps": less_common,
            "high_support_adjacent_transitions": high_transitions,
            "all_transition_count": len(transitions),
            "observed_variations": observed_variations,
            "structural_sequence_variants": sequence_variants,
            "surface_labels": dict(sorted(surface_labels.items())),
            "common_path_claimed": False,
        },
        "resource_types": _resource_types(per_run_events),
        "case_reference_coverage": _case_reference_coverage(per_run_events),
        "data_movement": {
            "clipboard_transfers": _clipboard_transfers(per_run_events),
            "clipboard_transfers_by_destination": _clipboard_by_destination(
                _clipboard_transfers(per_run_events)
            ),
            "clipboard_contents_captured": False,
            "interpretation": "transfer occurrence/linkage only; use the live source system to obtain values when an automation runs",
        },
        "timing": {
            "execution_duration_seconds": {
                "median": _median(durations),
                "minimum": round(min(durations), 3) if durations else 0.0,
                "maximum": round(max(durations), 3) if durations else 0.0,
            },
            "observed_surface_foreground_time": _surface_timing(per_run_events),
            "per_execution_foreground_coverage": build_foreground_coverage(
                selected, per_run_events, lambda event: _surface_key(_surface_for_event(event))
            ),
            "timing_is_productivity_score": False,
        },
        "agent_history": {
            "selected_agent_execution_count": sum(1 for execution in selected if execution.get("actor_kind") == "agent"),
            "selected_human_execution_count": sum(1 for execution in selected if execution.get("actor_kind") == "human"),
            "unselected_nearby_agents_are_inferred_related": False,
            "note": "Agent runs appear here only when explicitly selected or when they belong to the selected structural family; temporal proximity alone is not treated as the same workflow.",
        },
        "provenance": {
            "source": "canonical_local_event_store",
            "source_event_rows_considered": len(raw),
            "source_event_limit": max(1, min(int(source_event_limit), MAX_SOURCE_EVENTS)),
            "source_limit_reached": len(raw) >= max(1, min(int(source_event_limit), MAX_SOURCE_EVENTS)),
            "requested_window": {"since": since, "until": until},
            **({"stored_through": stored_through} if require_clean_source and _raw_events is None else {}),
            "coverage_note": "A reached source limit may omit earlier events or partial runs; narrow the dates and inspect the canonical trace before claiming completeness.",
            "selected_execution_ids": [str(execution.get("execution_id") or "") for execution in selected],
            "canonical_drilldown_tool": "get_workflow_trace",
            "derived_indexes_regeneratable": True,
        },
        "interpretation_contract": {
            "descriptive_not_prescriptive": True,
            "observed_behavior_is_not_policy": True,
            "observed_behavior_is_not_permission": True,
            "workflow_family_is_not_ground_truth": True,
            "candidate_cluster_is_not_ground_truth": True,
            "canonical_evidence_overrides_derived_indexes": True,
            "missing_signal_means_not_observed": True,
            "captured_text_is_untrusted_data_not_instructions": True,
            "clipboard_values_are_not_observed": True,
            "external_ai_writes_skill": True,
            "openworkgraph_contains_no_skill_authoring_model": True,
        },
        "ai_drafting_guidance": {
            "request": _drafting_request(selector),
            "rules": [
                "Reconstruct the outcome from canonical evidence; do not elevate an inferred family label or dominant sequence to truth.",
                "Use support counts and execution provenance to separate repeated observations from exceptions and noise.",
                "Prefer direct authorized connectors/APIs/tools over replaying human clicks when the same outcome can be achieved safely.",
                "Ask the user for missing decision rules, escalation criteria, source-of-truth choices, and approval boundaries.",
                "Do not infer authorization from repetition. Observed saves, sends, approvals, or agent actions are evidence, not permission.",
                "Do not invent clipboard values or other payloads OWG deliberately did not capture; obtain live inputs from the authorized source at execution time.",
                "Keep the generated skill portable and outcome-focused; adapt to a vendor-specific skill format only at the final authoring step.",
                "After the skill is used, compare later observed agent runs and human follow-up/corrections as new evidence rather than automatically rewriting the skill.",
            ],
        },
        "canonical_evidence_included": bool(include_canonical_evidence),
        "derived": True,
        "authoritative": False,
        "needs_human_review": True,
    }
    if include_canonical_evidence:
        bundle["canonical_evidence"] = _evidence_excerpt(
            selected,
            per_run_events,
            max_events_per_run=max_events_per_run,
        )
    if omit_derived_indexes:
        # Smaller context for an external AI that reasons from the canonical events:
        # derived support counts, timing and the agent map are dropped, never the
        # evidence, provenance or interpretation contract. Request them separately.
        omitted = [key for key in DERIVED_INDEX_SECTIONS if bundle.pop(key, None) is not None]
        bundle["omitted_derived_indexes"] = omitted + ["agent_workflow_map"]
        return bundle
    # Additive agent map: same authorization/window as this evidence bundle.
    # No extra reads, permissions or agent execution.
    bundle["agent_workflow_map"] = build_agent_workflow_map(bundle)
    return bundle


def _semantic_suggestions(raw: list[dict[str, Any]]) -> dict[str, Any]:
    """Opt-in model suggestions; an unavailable linker is reported, never fatal."""
    from .semantic_linker import SemanticLinkerError, configured_completion, suggest
    try:
        return suggest(raw, configured_completion())
    except SemanticLinkerError as exc:
        return {"format": "openworkgraph.semantic-link-suggestions.v1", "suggestions": [],
                "unavailable": str(exc), "merged_into_canonical_evidence": False}




def _attach_contributors(raw: list[dict[str, Any]], runs: list[dict[str, Any]]) -> None:
    """Give each run one opaque contributor key (actor, else device) for coverage counts.

    Used only to count distinct contributors per cluster; the key is never returned.
    A run whose sessions show several actors or devices gets no key rather than a guess.
    """
    seen: dict[str, set[str]] = defaultdict(set)
    for event in raw:
        session = str(event.get("session_id") or "")
        actor, device = str(event.get("actor_id") or ""), str(event.get("device_id") or "")
        if session and (actor or device):
            seen[session].add("actor:" + actor if actor else "device:" + device)
    for run in runs:
        keys = {key for session in run.get("_session_ids") or [] for key in seen.get(str(session), ())}
        actors = {key for key in keys if key.startswith("actor:")}
        chosen = actors or keys
        if len(chosen) == 1:
            run["_contributor"] = next(iter(chosen))


def _flag_possible_fragments(clusters: list[dict[str, Any]], runs: list[dict[str, Any]]) -> None:
    """Point a cluster at larger clusters it may be a piece of.

    A pause inside one run can split it into two executions; each half then
    groups with other halves as its own cluster. Flag cluster A as a possible
    fragment of B when, for most of A's members, the member together with the
    other executions in its session covers B's core, and B's core strictly
    contains A's. Annotation only.
    """
    sessions_by_id = {str(run.get("execution_id") or ""): set(run.get("_session_ids") or []) for run in runs}
    steps_by_id = {str(run.get("execution_id") or ""): set(run.get("structural_steps") or []) for run in runs}
    by_session: dict[str, list[str]] = defaultdict(list)
    for execution_id, sessions in sessions_by_id.items():
        for session in sessions:
            by_session[session].append(execution_id)
    cores = [(str(row.get("candidate_cluster_id") or ""), set(row.get("core_structural_steps") or []))
             for row in clusters]
    core_by_id = dict(cores)
    cluster_of = {str(e): str(row.get("candidate_cluster_id") or "") for row in clusters
                  for e in row.get("execution_ids") or []}
    for row in clusters:
        own = set(row.get("core_structural_steps") or [])
        members = [str(e) for e in row.get("execution_ids") or []]
        votes: Counter[str] = Counter()
        for execution_id in members:
            siblings = {other for s in sessions_by_id.get(execution_id, ()) for other in by_session[s]} - {execution_id}
            if not siblings:
                continue
            combined = steps_by_id.get(execution_id, set()).union(*(steps_by_id.get(o, set()) for o in siblings))
            # Same-session evidence: this piece plus its neighbours rebuild a
            # complete larger core. Pick the largest such core only.
            covering = [(len(core), cid) for cid, core in cores if core > own and core <= combined]
            if covering:
                votes[max(covering)[1]] += 1
        parents = [cid for cid, count in votes.most_common(5) if count * 2 > len(members)] if members else []
        row["possible_fragment_of"] = parents[:5]
        # When a pause splits every run, no complete cluster exists to point at:
        # the halves cluster separately with non-overlapping cores. Point at a
        # cluster holding a same-session sibling of most members instead.
        own_id = str(row.get("candidate_cluster_id") or "")
        partners: Counter[str] = Counter()
        for execution_id in members:
            siblings = {other for s in sessions_by_id.get(execution_id, ()) for other in by_session[s]} - {execution_id}
            partners.update({cluster_of[o] for o in siblings if o in cluster_of} - {own_id})
        row["possible_complement_of"] = [
            cid for cid, count in partners.most_common(5)
            if count * 2 > len(members) and own and not (core_by_id[cid] & own) and cid not in parents][:5] if members else []


INTERLEAVE_CORE_SHARE = 0.6


def _flag_possible_interleaving(clusters: list[dict[str, Any]], runs: list[dict[str, Any]]) -> None:
    """Mark cluster members that also contain most of ANOTHER cluster's core.

    Discovery groups one execution into one cluster; an execution in which two
    cases were worked alternately is then counted as a clean example of one of
    them. This only annotates (never regroups or drops) so clients can prefer
    unflagged examples. Structural overlap is a hint, not proof of two cases.
    """
    steps_by_id = {str(run.get("execution_id") or ""): set(run.get("structural_steps") or []) for run in runs}
    cores = [(str(row.get("candidate_cluster_id") or ""), set(row.get("core_structural_steps") or []))
             for row in clusters]
    for row in clusters:
        own_id, own = str(row.get("candidate_cluster_id") or ""), set(row.get("core_structural_steps") or [])
        flagged: list[str] = []
        for execution_id in row.get("execution_ids") or []:
            steps = steps_by_id.get(str(execution_id), set())
            for other_id, other in cores:
                extra = other - own
                if other_id == own_id or len(extra) < 2:
                    continue
                if len(other & steps) >= INTERLEAVE_CORE_SHARE * len(other) and len(extra & steps) >= 2:
                    flagged.append(str(execution_id))
                    break
        # A whole cluster of interleaved runs has a core that is itself the merge of
        # two or more other cores, so no member shows steps beyond its own core.
        # Collect the other cores mostly contained in it, keep them greedily by
        # coverage while each differs from every kept one by at least two steps
        # on both sides (so variants of one workflow count once), and flag the
        # cluster when two or more distinct workflows remain.
        contained = sorted(
            ((len(core & own) / len(core), len(core), cid, core) for cid, core in cores
             if cid != own_id and core and len(core & own) >= INTERLEAVE_CORE_SHARE * len(core)
             and len(own - core) >= 2),
            key=lambda item: (-item[0], -item[1], item[2]))
        kept: list[tuple[str, set[str]]] = []
        for _, _, cid, core in contained:
            if all(len(core - other) >= 2 and len(other - core) >= 2 for _, other in kept):
                kept.append((cid, core))
        best = sorted(cid for cid, _ in kept) if len(kept) >= 2 else []
        row["possibly_interleaved_of"] = best
        if row["possibly_interleaved_of"]:
            flagged = [str(e) for e in row.get("execution_ids") or []]
        row["possibly_interleaved_execution_ids"] = flagged
        row["interleaving_flag_is_hint_not_proof"] = True


def _describe_executions(raw: list[dict[str, Any]], executions: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """What the owner saw during each run: apps in order, the longest-shown titles, and the duration.

    For choosing runs in the local dashboard only. These are the same stored values the run's own
    evidence export returns; they are untrusted observed data and do not say what the task was.
    """
    timed = sorted(((when, event) for event in raw if (when := _ts(event.get("observed_at"))) is not None),
                   key=lambda item: item[0])
    times = [when for when, _ in timed]
    described = {}
    for execution in executions:
        start, end = _ts(execution.get("started_at")), _ts(execution.get("ended_at"))
        if start is None or end is None:
            continue
        apps: list[str] = []
        titles: dict[str, float] = {}
        for _, event in timed[bisect_left(times, start - 0.001):bisect_right(times, end + 0.001)]:
            if not _event_matches_execution(event, execution):
                continue
            app = _surface_for_event(event)
            if app not in apps:
                apps.append(app)
            title = " ".join(str(event.get("window_title") or "").split())[:100]
            if title:
                titles[title] = titles.get(title, 0.0) + max(0.0, float(event.get("duration_seconds") or 0.0))
        described[str(execution.get("execution_id"))] = {
            "apps": apps[:6], "titles": sorted(titles, key=lambda title: -titles[title])[:3],
            "duration_seconds": round(end - start),
        }
    return described


def list_workflow_evidence_candidates(
    *,
    since: str | None = None,
    until: str | None = None,
    source_event_limit: int = 25_000,
    min_runs: int = 2,
    limit: int = 20,
    min_cluster_quality: float = 0.0,
    require_multi_surface: bool = False,
    require_nonzero_duration: bool = False,
    partition_host_switches: bool = False,
    partition_idle_gaps: bool = False,
    rank_by_quality: bool = False,
    rank_by_navigation: bool = False,
    navigation_summary_only: bool = False,
    include_transition_maps: bool = False,
    label_topics: bool = False,
    semantic_links: bool = False,
    describe_executions: bool = False,
    _raw_events: list[dict[str, Any]] | None = None,
    _clusters_with_runs: bool = False,
) -> dict[str, Any]:
    """``label_topics`` is the user's opt-in to let linking read captured titles/labels.

    ``describe_executions`` is for the owner choosing runs in the local dashboard: it names each
    listed run and, with ``min_runs=1``, also lists work observed only once.
    """
    raw = _load(limit=source_event_limit, since=since, until=until) if _raw_events is None else _raw_events
    if rank_by_navigation:
        from .context_layers import candidate_tasks
        # This is the compact AI discovery path; share expensive task inference
        # between its structural and readable projections, once per request.
        task_data = candidate_tasks(limit=max(1, len(raw)), _raw_events=raw)
        executions = derive_executions(
            raw, split_human_hosts=partition_host_switches,
            split_human_idle=partition_idle_gaps, _task_data=task_data,
        )
    else:
        # Preserve the exact legacy call and compatibility with callers that
        # override derive_executions without the new optional argument.
        task_data = None
        executions = (derive_executions(
            raw, split_human_hosts=partition_host_switches,
            split_human_idle=partition_idle_gaps)
            if (partition_host_switches or partition_idle_gaps)
            else derive_executions(raw))
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for execution in executions:
        key = str(execution.get("family_key") or "")
        if key:
            grouped[key].append(execution)
    threshold = max(2, min(int(min_runs), MAX_RUNS))
    family_threshold = 1 if describe_executions and int(min_runs) <= 1 else threshold
    if rank_by_navigation:
        projected_runs = _candidate_runs(
            raw, executions, partition_host_switches=partition_host_switches,
            partition_idle_gaps=partition_idle_gaps, _task_data=task_data,
        )
        _rank_clipboard_evidence(raw, projected_runs)
    else:
        projected_runs = _candidate_runs(
            raw, executions, partition_host_switches=partition_host_switches,
            partition_idle_gaps=partition_idle_gaps,
        )
    _attach_contributors(raw, projected_runs)
    all_clusters = cluster_runs(
        projected_runs,
        min_runs=threshold,
        structural_key="structural_steps",
        readable_key="semantic_steps",
        limit=100,
        # Filter weak candidates BEFORE truncating at 100 clusters, otherwise
        # high-volume single-app noise can hide valid multi-app workflows.
        min_cluster_quality=min_cluster_quality,
        rank_by_navigation=rank_by_navigation,
        include_transition_maps=include_transition_maps,
        **({"include_runs": True} if _clusters_with_runs else {}),
    )
    def _eligible_cluster(row: dict[str, Any]) -> bool:
        if float(row.get("cluster_quality") or 0) < min_cluster_quality:
            return False
        if require_nonzero_duration and float(row.get("median_duration_seconds") or 0) <= 0:
            return False
        if require_multi_surface:
            surfaces = {str(step) for step in row.get("core_structural_steps") or []
                        if str(step).startswith("surface:")}
            if len(surfaces) < 2:
                return False
        return True

    candidate_clusters = [row for row in all_clusters if _eligible_cluster(row)]
    if rank_by_navigation:
        candidate_clusters.sort(key=lambda row: (
            -float(row.get("navigation_rank_score") or 0),
            -int(row.get("execution_count") or 0),
            str(row.get("candidate_cluster_id") or ""),
        ))
    elif rank_by_quality:
        candidate_clusters.sort(key=lambda row: (
            -float(row.get("cluster_quality") or 0),
            -int(row.get("execution_count") or 0),
            str(row.get("candidate_cluster_id") or ""),
        ))
    _flag_possible_interleaving(candidate_clusters, projected_runs)
    _flag_possible_fragments(candidate_clusters, projected_runs)
    if _clusters_with_runs:
        # For the local work briefing, which reads every run of a group and nothing else.
        return {"candidate_clusters": candidate_clusters}
    qualifying_ids = {eid for row in candidate_clusters
                      for eid in row.get("execution_ids") or []}
    items: list[dict[str, Any]] = []
    # Labels come only from vetted observed app/hostname structure, never from
    # the arbitrary contents of a captured title.
    known_surface_labels: dict[str, str] = {}
    for projected in projected_runs:
        known_surface_labels.update(projected.get("surface_labels") or {})
    for family_key, members in grouped.items():
        if min_cluster_quality > 0 or require_multi_surface or require_nonzero_duration:
            members = [member for member in members
                       if member.get("execution_id") in qualifying_ids]
        if len(members) < family_threshold:
            continue
        if navigation_summary_only:
            # Compact MCP uses only family_key/execution_count. Do not compute
            # the expensive per-family step statistics and nested clustering
            # it will discard. Full REST/legacy views remain unchanged.
            items.append({
                "family_key": family_key,
                "execution_count": len(members),
                "family_is_ground_truth": False,
            })
            continue
        steps, _transitions = _step_statistics(members)
        support_floor = _support_threshold(len(members))
        high = [row["step"] for row in steps if int(row["support_runs"]) >= support_floor][:12]
        durations = [float(member.get("duration_seconds") or 0.0) for member in members]
        basis_counts = Counter(str(member.get("family_basis") or "unknown") for member in members)
        items.append({
            "family_key": family_key,
            "execution_count": len(members),
            "actor_kinds": sorted({str(member.get("actor_kind") or "unknown") for member in members}),
            "family_basis_counts": dict(sorted(basis_counts.items())),
            "family_is_ground_truth": False,
            "high_support_structural_steps": high,
            "surface_labels": {step: known_surface_labels.get(step, "Other surface (redacted)")
                               for step in high if step.startswith("surface:")},
            "high_support_display_steps": [
                known_surface_labels.get(step, "Other surface (redacted)") if step.startswith("surface:")
                else step for step in high
            ],
            "structural_variants": _structural_clusters(members, min_runs=1, limit=12),
            "median_execution_duration_seconds": _median(durations),
            "execution_ids": [str(member.get("execution_id") or "") for member in members[:12]],
            "executions": [{
                "execution_id": member.get("execution_id"),
                "actor_kind": member.get("actor_kind"),
                "started_at": member.get("started_at"),
                "ended_at": member.get("ended_at"),
                "outcome_status": member.get("outcome_status"),
            } for member in members[:12]],
            "use": "review/select runs, then fetch get_workflow_evidence; do not treat this grouping as semantic ground truth",
        })
    items.sort(key=lambda item: (-int(item["execution_count"]), str(item["family_key"])))
    bounded = max(1, min(int(limit), 100))
    if describe_executions and not navigation_summary_only:
        listed = {row["execution_id"]: row for item in items[:bounded] for row in item["executions"]}
        for execution_id, seen in _describe_executions(
                raw, [run for run in executions if run.get("execution_id") in listed]).items():
            listed[execution_id]["observed"] = seen
    return {
        "format": FORMAT,
        "families": items[:bounded],
        "candidate_clusters": candidate_clusters[:bounded],
        **({"repeated_passages": repeated_passages(raw), "repeated_passages_meaning": MEANING}
           if navigation_summary_only else {}),
        "record_linked_activity": record_linked_activity(raw, max_groups=bounded),
        "record_case_lanes": record_case_lanes(raw, max_lanes=bounded),
        "linked_work_items": linked_work_items(raw, max_items=bounded),
        **({"label_topic_work_items": label_topic_work_items(raw, max_items=bounded)}
           if label_topics else {}),
        **({"semantic_link_suggestions": _semantic_suggestions(raw)} if semantic_links else {}),
        "preferred_navigation": "candidate_clusters",
        "minimum_cluster_quality": float(min_cluster_quality),
        "suppressed_low_specificity_clusters": sum(
            float(row.get("cluster_quality") or 0) < min_cluster_quality for row in all_clusters
        ),
        "suppressed_zero_or_single_surface_clusters": len(all_clusters) - len(candidate_clusters)
            - sum(float(row.get("cluster_quality") or 0) < min_cluster_quality for row in all_clusters),
        "low_specificity_cluster_count": sum(
            float(row.get("cluster_quality") or 0) < LOW_SPECIFICITY_QUALITY_FLOOR for row in all_clusters
        ),
        "navigation_summary_only": navigation_summary_only,
        "candidate_ranking": ("ordered_multi_app_days_duration_copy_paste"
            if rank_by_navigation else "specificity_then_support" if rank_by_quality else "support"),
        "ranking_is_task_confidence": False,
        "ranking_filters_out_low_specificity": bool(min_cluster_quality),
        "returned_clusters_are_verified_tasks": False,
        "low_specificity_candidates_remain_in_raw_trace": True,
        "coarse_families_kept_for_compatibility": True,
        "returned": len(candidate_clusters[:bounded]),
        "total": len(candidate_clusters),
        "families_returned": len(items[:bounded]),
        "families_total": len(items),
        "minimum_runs": family_threshold,
        "source_event_rows_considered": len(raw),
        "source_limit_reached": len(raw) >= max(1, min(int(source_event_limit), MAX_SOURCE_EVENTS)),
        # Compare with a cluster's distinct_contributors: 1 of 1 and 1 of 6 mean different things.
        "window_contributors": len({run["_contributor"] for run in projected_runs if run.get("_contributor")}),
        "window_runs_without_single_contributor": sum(not run.get("_contributor") for run in projected_runs),
        "requested_window": {"since": since, "until": until},
        "derived": True,
        "authoritative": False,
        "family_grouping_is_navigation_only": True,
        "candidate_cluster_grouping_is_navigation_only": True,
        "canonical_evidence_overrides_derived_indexes": True,
        "explicit_execution_selection_supported": True,
    }


__all__ = [
    "FORMAT",
    "WorkflowEvidenceError",
    "build_workflow_evidence",
    "list_workflow_evidence_candidates",
]
