from __future__ import annotations

"""Conservative resource + agent continuity context for connected AI.

This module never decides what a task "is". It projects already-authorized AI
context into stable resource nodes, explicit evidence-backed relations, and
bounded candidate sets. Temporal proximity is exposed as ambiguity, not proof.
"""

from datetime import datetime, timedelta, timezone
from heapq import heappop, heappush, merge
import math
import re
from typing import Any


_TOKEN_RE = re.compile(r"[^\W_][\w.-]{2,}")
_REDACTED_TOKEN_RE = re.compile(r"^(?:PERSON|EMAIL|PHONE|PERSONNUMMER|ID)_[0-9A-F]{4,}$", re.I)
_STOP_TOKENS = {
    "gmail", "google", "chrome", "safari", "firefox", "edge", "browser",
    "salesforce", "notion", "slack", "teams", "microsoft", "outlook",
    "excel", "word", "powerpoint", "drive", "sheet", "sheets", "document",
    "documents", "window", "page", "home", "inbox", "draft", "drafts",
    "github", "jira", "linear", "claude", "chatgpt", "codex", "cursor",
    "hubspot", "zendesk", "servicenow", "asana",
    "renewal", "pricing", "price", "customer", "account", "contract", "quote",
    "invoice", "issue", "ticket", "project", "review", "update", "request",
    "order", "report", "task", "case",
    # Linking words join unrelated titles ("Invoice 12 from A", "Invoice 13 from B"). Shorter ones never count.
    "about", "after", "before", "have", "into", "over", "their", "then", "there", "these",
    "were", "when", "where", "which", "will",
    # Words on buttons and links. Two titles that both say "Open" have nothing in common.
    "open", "close", "save", "send", "reply", "forward", "edit", "create", "delete", "remove", "search", "share",
    "copy", "paste", "submit", "cancel", "confirm", "select", "view", "show", "download", "upload", "print",
    "attach", "apply", "approve", "back", "next", "previous", "more", "menu", "button", "link", "click", "sign",
    "login", "logout", "settings", "help", "file", "files", "folder", "email", "mail", "message", "messages",
    "chat", "thread", "record", "form", "list", "details", "comment", "comments", "untitled", "with", "from",
    "this", "that", "your",
    "öppna", "stäng", "spara", "skicka", "svara", "redigera", "skapa", "radera", "sök", "dela", "visa", "avbryt",
    "godkänn", "ladda", "inkorg", "utkast", "meddelande", "från",
}
_MAX_HINT = 240
_MAX_RELATION_GAP = 1800
_MAX_AGENT_RUNS = 12
_MAX_RELATIONS = 24
_MAX_CANDIDATES = 12
_MAX_RESOURCE_EVENT_IDS = 12
_MAX_RESOURCE_APPS = 6
_MAX_HINT_TERM = 80
_MAX_TAB_ID = 160
_MAX_EVENT_ID = 200
_MAX_EXECUTION_ID = 200


def _bounded(value: Any, limit: int = _MAX_HINT) -> str:
    text = str(value or "").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _identity_token(value: Any, limit: int = _MAX_TAB_ID) -> str:
    """Identity is exact; truncation or whitespace normalization can create collisions."""
    if not isinstance(value, str) or not 0 < len(value) <= limit:
        return ""
    if any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in value):
        return ""
    return value


def _ts(value: Any) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(str(value or "").replace("Z", "+00:00"))
        return parsed if parsed.tzinfo is not None else None
    except Exception:
        return None


def _metadata(item: dict[str, Any]) -> dict[str, Any]:
    value = item.get("metadata")
    return value if isinstance(value, dict) else {}


def _pointer_token(value: Any, prefix: str) -> str:
    # The canonical store validates keyed hexadecimal references. This
    # consumer also accepts older opaque alphanumeric tokens, without
    # pretending to verify their origin or rewriting their identity.
    if not isinstance(value, str) or not value.startswith(prefix):
        return ""
    payload = value[len(prefix):]
    return value if re.fullmatch(r"[A-Za-z0-9_-]{1,128}", payload) else ""


def _pointer_hint(value: Any, limit: int) -> str:
    if isinstance(value, str) and 0 < len(value) <= limit and re.fullmatch(r"[A-Za-z0-9._:-]+", value):
        return value
    return ""


def _exact_locator(value: Any) -> str:
    # A locator is navigation material, not display text. A truncated
    # locator can point to the wrong record; never manufacture one.
    if (not isinstance(value, str) or not 0 < len(value) <= 320
            or value != value.strip() or "://" in value
            or any(ord(char) < 32 or ord(char) == 127 or char in "?#" for char in value)):
        return ""
    return value


def extract_resource_pointers(item: dict[str, Any]) -> list[dict[str, Any]]:
    """Return only stable, bounded resource identity from one authorized row.

    Deliberately omitted: local file paths, file hashes, file sizes, message
    contents, arbitrary metadata and full URLs. A resolver locator is retained
    only if it is already present in the authorized input (for example after the
    existing Full-detail local resolution step).
    """
    meta = _metadata(item)
    pointers: list[dict[str, Any]] = []

    reference = meta.get("resource_reference")
    if isinstance(reference, dict):
        token = _pointer_token(reference.get("resource_ref"), "owg:r:")
        if token:
            pointer = {
                "provider": _pointer_hint(reference.get("provider"), 64),
                "resource_kind": _pointer_hint(reference.get("resource_kind"), 64),
                "host": _pointer_hint(reference.get("host"), 253),
                "resource_ref": token,
                "resolution": _pointer_hint(reference.get("resolution", "observed"), 48),
            }
            locator = _exact_locator(reference.get("resolver_locator"))
            if locator:
                pointer["resolver_locator"] = locator
            pointers.append({k: v for k, v in pointer.items() if v})

    file_reference = meta.get("file_reference")
    if isinstance(file_reference, dict):
        token = _pointer_token(file_reference.get("file_ref"), "owg:f:")
        if token:
            pointers.append({
                "provider": "local_file",
                "resource_kind": "file",
                "resource_ref": token,
                "resolution": "observed",
            })

    # Keep order deterministic while de-duplicating malformed duplicate metadata.
    seen: set[str] = set()
    output: list[dict[str, Any]] = []
    for pointer in pointers:
        key = str(pointer.get("resource_ref") or "")
        if key and key not in seen:
            seen.add(key)
            output.append(pointer)
    return output


def observed_resource_refs(evidence: list[dict[str, Any]]) -> set[str]:
    """Distinct stable pointers on observations that can be placed in time."""
    return {
        pointer["resource_ref"]
        for item in evidence
        if isinstance(item, dict) and _ts(item.get("observed_at")) is not None
        for pointer in extract_resource_pointers(item)
    }


def supplement_reference_tail(
    evidence: list[dict[str, Any]],
    reference_tail: list[dict[str, Any]],
    *,
    max_resources: int,
) -> list[dict[str, Any]]:
    """Return only additional opaque references, leaving rich evidence intact.

    The reference endpoint has already applied its independent history grant.
    Do not copy rich fields or locators from its response. Existing references
    must not be re-counted merely because the same event was projected twice.
    """
    cap = max(1, min(24, int(max_resources)))
    seen = observed_resource_refs(evidence)
    if len(seen) >= cap:
        return []
    valid = []
    for item in reference_tail:
        if isinstance(item, dict) and (when := _ts(item.get("observed_at"))) is not None:
            valid.append((when, item))
    valid.sort(key=lambda pair: pair[0], reverse=True)
    additional = []
    for _, item in valid:
        metadata = {}
        for pointer in extract_resource_pointers(item):
            ref = pointer["resource_ref"]
            if ref in seen or len(seen) >= cap:
                continue
            if ref.startswith("owg:f:"):
                metadata["file_reference"] = {"file_ref": ref}
            else:
                metadata["resource_reference"] = {
                    field: pointer[field]
                    for field in ("resource_ref", "provider", "resource_kind", "host", "resolution")
                    if field in pointer
                }
            seen.add(ref)
        if metadata:
            event_id = item.get("event_id")
            additional.append({
                "event_id": _identity_token(event_id, _MAX_EVENT_ID),
                "observed_at": item["observed_at"],
                "metadata": metadata,
            })
        if len(seen) >= cap:
            break
    return additional


def continuity_agent_since(evidence: list[dict[str, Any]]) -> str | None:
    """Bound the agent lookup from the earliest valid observation, not input order."""
    timestamps = [
        when for item in evidence if isinstance(item, dict)
        if (when := _ts(item.get("observed_at"))) is not None
    ]
    if not timestamps:
        return None
    earliest = min(timestamps)
    try:
        return (earliest - timedelta(minutes=10)).isoformat()
    except OverflowError:
        return earliest.isoformat()


def continuity_agent_window(
    evidence: list[dict[str, Any]],
    snapshot_at: str | None,
    *,
    now: datetime | None = None,
) -> dict[str, str]:
    """Build a bounded structural agent lookup even when human capture is quiet.

    A fallback is a navigation window, not evidence that a run occurred.
    The local transport and endpoint independently enforce saved-history access.
    Exclude observations after the chosen snapshot from the lookup anchor.
    """
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("agent lookup clock must be timezone aware")
    snapshot = _ts(snapshot_at)
    if snapshot is not None and snapshot <= now:
        end = snapshot
        upper_basis = "pulse_snapshot"
    else:
        end = now
        upper_basis = "query_clock"
    observed = [
        item for item in evidence
        if isinstance(item, dict)
        and (when := _ts(item.get("observed_at"))) is not None
        and when <= end
    ]
    since = continuity_agent_since(observed)
    basis = "earliest_observation_minus_ten_minutes"
    if since is None or _ts(since) >= end:
        # A quiet desktop does not mean an idle AI agent. Keep an independent
        # recent window, rather than requesting all saved history.
        try:
            since = (end - timedelta(hours=24)).isoformat()
        except OverflowError:
            since = datetime.min.replace(tzinfo=end.tzinfo).isoformat()
        basis = "recent_24_hour_agent_fallback"
    return {
        "since": since,
        "until": end.isoformat(),
        "basis": basis,
        "upper_bound_basis": upper_basis,
    }


def _hint_tokens(item: dict[str, Any]) -> set[str]:
    values = [
        item.get("window_title"),
        item.get("target_label"),
        item.get("work_surface"),
    ]
    tokens: set[str] = set()
    for value in values:
        for match in _TOKEN_RE.finditer(str(value or "")):
            raw = match.group()
            # Do not publish arbitrarily long "terms" or truncate them into
            # false identity matches. finditer avoids materializing all tokens.
            if len(raw) > _MAX_HINT_TERM:
                continue
            token = raw.casefold()
            if token in _STOP_TOKENS:
                continue
            if len(token) < 4 and not _REDACTED_TOKEN_RE.fullmatch(raw):
                continue
            if token.isdigit():
                continue
            tokens.add(token)
            if len(tokens) >= 24:
                return tokens
    return tokens


def _resource_rows(recent_evidence: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    rows: list[dict[str, Any]] = []
    counts = {
        "nonresolvable_message_references_observed": 0,
        "resource_rows_with_invalid_timestamp": 0,
        "invalid_resource_pointer_occurrences": 0,
        "invalid_file_pointer_occurrences": 0,
        "event_ids_with_unparseable_timestamp": 0,
        "duplicate_resource_projections_omitted": 0,
        "repeated_event_ref_distinct_projections": 0,
        "resource_rows_without_exact_event_id": 0,
        "conflicting_event_ids": 0,
    }
    seen_projections: set[tuple[Any, ...]] = set()
    seen_event_refs: set[tuple[str, str]] = set()
    event_times: dict[str, datetime] = {}
    conflicted_events: set[str] = set()
    unplaceable_events: set[str] = set()
    for item in recent_evidence:
        if not isinstance(item, dict):
            continue
        meta = _metadata(item)
        if isinstance(meta.get("message_reference"), dict):
            # Current Outlook observation can identify a selected message by
            # subject/time but cannot resolve it through a stable provider ID.
            counts["nonresolvable_message_references_observed"] += 1
        pointers = extract_resource_pointers(item)
        # Report rejected pointer fields even when an independent valid
        # pointer on the same row survives. Do not retain the malformed value.
        for key, prefix, counter in (
            ("resource_reference", "owg:r:", "invalid_resource_pointer_occurrences"),
            ("file_reference", "owg:f:", "invalid_file_pointer_occurrences"),
        ):
            if key in meta and not any(p["resource_ref"].startswith(prefix) for p in pointers):
                counts[counter] += 1
        observed = _ts(item.get("observed_at"))
        event_id = _identity_token(item.get("event_id"), _MAX_EVENT_ID)
        if event_id:
            if observed is None:
                unplaceable_events.add(event_id)
            else:
                previous_time = event_times.setdefault(event_id, observed)
                if previous_time != observed:
                    conflicted_events.add(event_id)
        if not pointers:
            continue
        if observed is None:
            counts["resource_rows_with_invalid_timestamp"] += 1
            continue
        try:
            duration = float(item.get("duration_seconds") or 0)
            ended = observed + timedelta(seconds=duration) if math.isfinite(duration) and duration > 0 else observed
        except (ValueError, TypeError, OverflowError):
            # A malformed duration cannot turn an observation into an unbounded
            # interval or make all otherwise valid recent evidence unavailable.
            ended = observed
        tokens = _hint_tokens(item)
        if not event_id:
            counts["resource_rows_without_exact_event_id"] += 1
        for pointer in pointers:
            row = {
                "pointer": pointer,
                "event_id": event_id,
                "observed_at": observed,
                "ended_at": ended,
                "app": _bounded(item.get("app"), 120),
                "display_hint": _bounded(item.get("window_title") or item.get("target_label"), _MAX_HINT),
                "tokens": tokens,
                "tab_context_id": _identity_token(item.get("tab_context_id")),
                "browser_session_id": _identity_token(item.get("browser_session_id")),
            }
            if row["event_id"]:
                # An exact replay of the same projected occurrence is not
                # another observation. Never collapse anonymous rows or choose
                # between different projections that happen to share an ID.
                event_ref = (row["event_id"], pointer["resource_ref"])
                projection = (
                    event_ref, tuple(sorted(pointer.items())), observed, ended,
                    row["app"], row["display_hint"], frozenset(tokens),
                    row["tab_context_id"], row["browser_session_id"],
                )
                if projection in seen_projections:
                    counts["duplicate_resource_projections_omitted"] += 1
                    continue
                if event_ref in seen_event_refs:
                    counts["repeated_event_ref_distinct_projections"] += 1
                seen_projections.add(projection)
                seen_event_refs.add(event_ref)
            rows.append(row)
    counts["event_ids_with_unparseable_timestamp"] = len(unplaceable_events)
    # A duplicate label with an unplaceable observation cannot be verified
    # to name the same instant, even if it carries no resource pointer.
    conflicted_events.update(unplaceable_events & event_times.keys())
    counts["conflicting_event_ids"] = len(conflicted_events)
    # A canonical event ID cannot name two different or unverified instants.
    # Keep placeable observations but withhold ambiguous source citations.
    for row in rows:
        if row["event_id"] in conflicted_events:
            row["event_id"] = ""
            row["event_id_conflicted"] = True
    rows.sort(key=lambda row: row["observed_at"])
    return rows, counts


def _summarize_resources(rows: list[dict[str, Any]], max_resources: int) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        pointer = row["pointer"]
        ref = str(pointer.get("resource_ref") or "")
        if not ref:
            continue
        bucket = grouped.setdefault(ref, {
            **pointer,
            "first_seen": row["observed_at"],
            "last_seen": row["observed_at"],
            "last_seen_event_id": row["event_id"] or None,
            "observation_count": 0,
            "evidence_event_ids": {},
            "apps": {},
            "display_hint": "",
            "pointer_evidence_event_id": row["event_id"] or None,
            "pointer_observed_at": row["observed_at"].isoformat(),
            "_navigation_signatures": set(),
            "_navigation_row": None,
            "_descriptor_values": {field: set() for field in ("provider", "resource_kind", "host")},
        })
        # Keep the original pointer provenance, but do not expose one
        # arbitrary locator when the same opaque token names conflicting
        # navigation targets. Missing fields are not contradictory evidence.
        for field, values in bucket["_descriptor_values"].items():
            if pointer.get(field) and len(values) < 2:
                values.add(pointer[field])
        locator = pointer.get("resolver_locator")
        if locator:
            signature = tuple(pointer.get(field, "") for field in ("provider", "resource_kind", "host", "resolver_locator"))
            if len(bucket["_navigation_signatures"]) < 2:
                bucket["_navigation_signatures"].add(signature)
            if row["event_id"] and (
                bucket["_navigation_row"] is None
                or row["observed_at"] >= bucket["_navigation_row"]["observed_at"]
            ):
                bucket["_navigation_row"] = row
        bucket["first_seen"] = min(bucket["first_seen"], row["observed_at"])
        if row["observed_at"] > bucket["last_seen"] or (
            row["observed_at"] == bucket["last_seen"] and not bucket["last_seen_event_id"]
        ):
            bucket["last_seen"] = row["observed_at"]
            bucket["last_seen_event_id"] = row["event_id"] or None
        bucket["observation_count"] += 1
        if row["event_id"]:
            bucket["evidence_event_ids"].setdefault(row["event_id"], None)
        if row["app"]:
            bucket["apps"].setdefault(row["app"], None)
        if row["display_hint"]:
            bucket["display_hint"] = row["display_hint"]
            bucket["display_hint_event_id"] = row["event_id"] or None
            bucket["display_hint_observed_at"] = row["observed_at"].isoformat()

    resources = sorted(grouped.values(), key=lambda item: item["last_seen"], reverse=True)[:max_resources]
    output: list[dict[str, Any]] = []
    for item in resources:
        projected = {k: v for k, v in item.items() if not k.startswith("_") and k != "resolver_locator"}
        conflicts = sorted(field for field, values in item["_descriptor_values"].items() if len(values) > 1)
        if conflicts:
            projected["conflicting_pointer_descriptor_fields"] = conflicts
        signatures = item["_navigation_signatures"]
        witness = item["_navigation_row"]
        if conflicts or len(signatures) > 1:
            projected["resolver_locator_status"] = "conflicting_observations"
        elif signatures and witness is None:
            projected["resolver_locator_status"] = "no_exact_event_citation"
        elif witness is not None:
            # The locator must be compatible with the original pointer
            # descriptor. Do not join provider/kind/host from unrelated rows.
            descriptor = witness["pointer"]
            if all(descriptor.get(field) == projected.get(field)
                   for field in ("provider", "resource_kind", "host")):
                projected["resolver_locator"] = descriptor["resolver_locator"]
                projected["resolver_locator_status"] = "observed"
                projected["resolver_locator_event_id"] = witness["event_id"]
                projected["resolver_locator_observed_at"] = witness["observed_at"].isoformat()
            else:
                projected["resolver_locator_status"] = "incomplete_descriptor_match"
        output.append({
            **projected,
            "first_seen": item["first_seen"].isoformat(),
            "last_seen": item["last_seen"].isoformat(),
            "evidence_event_ids": list(item["evidence_event_ids"])[-_MAX_RESOURCE_EVENT_IDS:],
            "apps": list(item["apps"])[:_MAX_RESOURCE_APPS],
            "evidence_event_ids_omitted_by_limit": max(0, len(item["evidence_event_ids"]) - _MAX_RESOURCE_EVENT_IDS),
            "apps_omitted_by_limit": max(0, len(item["apps"]) - _MAX_RESOURCE_APPS),
        })
    return output


def _resource_internal(rows: list[dict[str, Any]], refs: set[str]) -> dict[str, dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        ref = str(row["pointer"].get("resource_ref") or "")
        if ref not in refs:
            continue
        bucket = grouped.setdefault(ref, {"observations": []})
        bucket["observations"].append(row)
    return grouped


def _gap_seconds(left: tuple[datetime, datetime], right: tuple[datetime, datetime]) -> float:
    if left[1] < right[0]:
        return (right[0] - left[1]).total_seconds()
    if right[1] < left[0]:
        return (left[0] - right[1]).total_seconds()
    return 0.0


def _pair_relation(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any] | None:
    """Classify a single observation pair; all hints must share that witness."""
    gap = _gap_seconds(
        (left["observed_at"], left["ended_at"]),
        (right["observed_at"], right["ended_at"]),
    )
    if gap > _MAX_RELATION_GAP:
        return None
    left_session, right_session = left.get("browser_session_id"), right.get("browser_session_id")
    same_tab = bool(
        left["tab_context_id"] and left["tab_context_id"] == right["tab_context_id"]
        and not (left_session and right_session and left_session != right_session)
    )
    shared_terms = sorted(left["tokens"] & right["tokens"])
    if same_tab and shared_terms:
        kind, score, status, merge = "same_tab_and_shared_context", 0.88, "possible", True
    elif shared_terms and gap <= 900:
        kind, score, status, merge = "shared_context_hint", 0.75, "possible", True
    elif same_tab and gap <= 300:
        kind, score, status, merge = "same_tab_context", 0.50, "ambiguous", False
    elif gap <= 120:
        kind, score, status, merge = "temporal_proximity", 0.35, "ambiguous", False
    else:
        return None
    relation = {
        "relation": kind,
        "confidence": score,
        "association_status": status,
        "gap_seconds": gap,
        "evidence_event_ids": list(dict.fromkeys(
            event for event in (left["event_id"], right["event_id"]) if event
        )),
        "proves_same_work": False,
        "_merge_candidate": merge,
    }
    if shared_terms:
        relation["shared_context_terms"] = shared_terms[:4]
    witness_basis = (
        "missing_event_id" if not left["event_id"] or not right["event_id"]
        else ("same_event_id" if left["event_id"] == right["event_id"] else "")
    )
    if left.get("event_id_conflicted") or right.get("event_id_conflicted"):
        witness_basis = "conflicting_event_id"
    if witness_basis:
        # Without two independently citable events, lexical and tab hints
        # cannot support a pair candidate. Retain only close temporal evidence.
        if gap > 120:
            return None
        relation.update(
            relation="temporal_proximity", confidence=0.35,
            association_status="ambiguous", _merge_candidate=False,
            witness_basis=witness_basis,
        )
        relation.pop("shared_context_terms", None)
    return relation


def _eligible_pairs(left_rows: list[dict[str, Any]], right_rows: list[dict[str, Any]]):
    """Yield each pair within the time window exactly once.

    Inputs are in ascending start-time order. Expiration uses end times, not
    start times, so a long observation cannot hide a shorter expired one.
    Runtime is proportional to the input plus eligible pairs (and heap work),
    rather than repeatedly scanning all expired observations.
    """
    def entries(rows, side):
        for index, row in enumerate(rows):
            yield row["observed_at"], side, index, row

    active = ({}, {})
    expiration = ([], [])
    for start, side, index, row in merge(entries(left_rows, 0), entries(right_rows, 1)):
        for stream in (0, 1):
            heap = expiration[stream]
            while heap and (start - heap[0][0]).total_seconds() > _MAX_RELATION_GAP:
                _, expired_index = heappop(heap)
                del active[stream][expired_index]

        for other_index, other in active[1 - side].items():
            if side == 0:
                yield index, other_index, row, other
            else:
                yield other_index, index, other, row
        active[side][index] = row
        heappush(expiration[side], (row["ended_at"], index))


def _resource_relations(resources: list[dict[str, Any]], internal: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    relations: list[dict[str, Any]] = []
    refs = [str(item.get("resource_ref") or "") for item in resources]
    for index, left_ref in enumerate(refs):
        left = internal.get(left_ref) or {}
        for right_ref in refs[index + 1:]:
            right = internal.get(right_ref) or {}
            best = None
            best_key = None
            for li, ri, left_row, right_row in _eligible_pairs(
                left.get("observations", []), right.get("observations", [])
            ):
                witness = _pair_relation(left_row, right_row)
                if witness is None:
                    continue
                # Preserve the original left/right observation ordering for
                # equal-strength, equal-gap witnesses, independently of sweep order.
                key = (-witness["confidence"], witness["gap_seconds"], li, ri)
                if best_key is None or key < best_key:
                    best, best_key = witness, key
            if best is not None:
                relations.append({
                    "left_resource_ref": left_ref,
                    "right_resource_ref": right_ref,
                    **best,
                    "gap_seconds": round(best["gap_seconds"], 1),
                })
    relations.sort(key=lambda item: (-float(item["confidence"]), float(item["gap_seconds"])))
    return relations


def _agent_summary(execution: dict[str, Any]) -> dict[str, Any] | None:
    execution_id = _identity_token(execution.get("execution_id"), _MAX_EXECUTION_ID)
    if not execution_id.startswith("execution:") or execution_id == "execution:":
        return None
    descriptor = execution.get("agent")
    agent = {
        field: _bounded(descriptor[field], 160)
        for field in ("name", "provider", "framework")
        if isinstance(descriptor, dict) and isinstance(descriptor.get(field), str)
    }
    start, end = _ts(execution.get("started_at")), _ts(execution.get("ended_at"))
    out = {
        "execution_id": execution_id,
        "started_at": start.isoformat() if start is not None else None,
        "ended_at": end.isoformat() if end is not None else None,
        "agent": {field: value for field, value in agent.items() if value},
        "workspace_ref": _identity_token(execution.get("workspace_ref"), _MAX_EVENT_ID),
        "outcome_status": _bounded(execution["outcome_status"], 80) if isinstance(execution.get("outcome_status"), str) else None,
        "complete_boundary_observed": execution.get("complete_boundary_observed") if isinstance(execution.get("complete_boundary_observed"), bool) else None,
        "observation_level": _bounded(execution["observation_level"], 80) if isinstance(execution.get("observation_level"), str) else None,
    }
    parent_status = execution.get("parent_link_status")
    if parent_status in ("not_established", "ambiguous_handoff", "cyclic_handoff"):
        out["parent_link_status"] = parent_status
    elif parent_status == "unique_observed_handoff":
        parent = _identity_token(execution.get("parent_execution_id"), _MAX_EXECUTION_ID)
        if parent.startswith("execution:") and parent != "execution:" and parent != execution_id:
            out["parent_execution_id"] = parent
            out["parent_link_status"] = parent_status
        else:
            out["parent_link_status"] = "not_established"
    for field in ("child_execution_count_observed", "child_execution_ids_omitted_by_limit"):
        value = execution.get(field)
        if type(value) is int and value >= 0:
            out[field] = value
    return {k: v for k, v in out.items() if v not in (None, "", [], {})}


def _agent_interval(agent: dict[str, Any]) -> tuple[datetime, datetime, str] | None:
    start = _ts(agent.get("started_at"))
    end = _ts(agent.get("ended_at"))
    if start is None:
        return None
    if end is None or end < start:
        return start, start, "start_only"
    return start, end, "reported_start_and_end"


def _agent_relations(
    resources: list[dict[str, Any]],
    internal: dict[str, dict[str, Any]],
    agent_executions: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, int]]:
    summaries = [summary for raw in agent_executions if isinstance(raw, dict) if (summary := _agent_summary(raw))]
    by_id: dict[str, dict[str, Any]] = {}
    conflicts: set[str] = set()
    duplicate_count = 0
    for summary in summaries:
        execution_id = summary["execution_id"]
        if execution_id not in by_id:
            by_id[execution_id] = summary
        elif (
            {k: v for k, v in by_id[execution_id].items() if k not in ("started_at", "ended_at")}
            == {k: v for k, v in summary.items() if k not in ("started_at", "ended_at")}
            and _ts(by_id[execution_id].get("started_at")) == _ts(summary.get("started_at"))
            and _ts(by_id[execution_id].get("ended_at")) == _ts(summary.get("ended_at"))
        ):
            duplicate_count += 1
        else:
            # There is no basis for selecting one conflicting run projection
            # or combining its start, end and outcome with another.
            conflicts.add(execution_id)
    eligible = [
        (summary, _agent_interval(summary))
        for execution_id, summary in by_id.items() if execution_id not in conflicts
    ]
    # The upstream response is normally recent-first, but the graph must
    # not depend on input ordering. Valid observed instants precede unknown
    # timestamps, and Python's stable sort preserves order for equal instants.
    eligible.sort(
        key=lambda item: (item[1] is not None, item[1][1] if item[1] is not None else None),
        reverse=True,
    )
    selected = eligible[:_MAX_AGENT_RUNS]
    agents = [summary for summary, _interval in selected]
    visible_ids = {agent["execution_id"] for agent in agents}
    for agent in agents:
        if agent.get("parent_execution_id"):
            agent["parent_execution_visible"] = agent["parent_execution_id"] in visible_ids
    counts = {
        "agent_runs_with_valid_ids_in_input": len(summaries),
        "agent_input_rows_without_valid_execution_id": len(agent_executions) - len(summaries),
        "distinct_agent_execution_ids_in_input": len(by_id),
        "duplicate_agent_projections_omitted": duplicate_count,
        "conflicting_agent_execution_ids_excluded": len(conflicts),
        "agent_runs_omitted_by_limit": len(eligible) - len(agents),
        "eligible_agent_runs_without_valid_start": sum(interval is None for _, interval in eligible),
    }
    relations: list[dict[str, Any]] = []
    for agent, interval in selected:
        if interval is None:
            continue
        # A reversed or missing end cannot establish a run interval.
        start, end, interval_basis = interval
        for resource in resources:
            ref = str(resource.get("resource_ref") or "")
            observations = (internal.get(ref) or {}).get("observations") or []
            if not observations:
                continue
            def gap_for(row):
                return _gap_seconds((row["observed_at"], row["ended_at"]), (start, end))
            citable = [row for row in observations if row["event_id"]]
            if not citable:
                continue
            witness = min(citable, key=gap_for)
            gap = gap_for(witness)
            if gap == 0 and interval_basis == "reported_start_and_end":
                score, status, kind = 0.60, "possible", "temporal_overlap"
            elif gap <= 300:
                score, status, kind = 0.45, "ambiguous", "temporal_proximity"
            else:
                continue
            relations.append({
                "resource_ref": ref,
                "execution_id": agent["execution_id"],
                "relation": kind,
                "confidence": score,
                "association_status": status,
                "gap_seconds": round(max(0.0, gap), 1),
                "evidence_event_ids": [witness["event_id"]] if witness["event_id"] else [],
                "agent_interval_basis": interval_basis,
                "proves_same_work": False,
            })
    relations.sort(key=lambda item: (-float(item["confidence"]), float(item["gap_seconds"])))
    return agents, relations, counts


def _select_candidate_groups(groups: list[tuple[list[str], dict[str, Any] | None]]) -> list[tuple[list[str], dict[str, Any] | None]]:
    """Prefer broad resource coverage, preserving evidence rank for ties.

    The groups are already ranked (strongest pair first, then singletons
    in resource recency order). Only rebalance when truncation is necessary.
    This is a deterministic greedy coverage heuristic, not a task inference
    or a claim that the selected set is globally optimal.
    """
    if len(groups) <= _MAX_CANDIDATES:
        return groups
    remaining = list(range(len(groups)))
    covered: set[str] = set()
    selected: list[int] = []
    while remaining and len(selected) < _MAX_CANDIDATES:
        best = max(remaining, key=lambda index: (len(set(groups[index][0]) - covered), -index))
        remaining.remove(best)
        selected.append(best)
        covered.update(groups[best][0])
    # Preserve the existing rank order within the selected subset.
    return [groups[index] for index in sorted(selected)]


def _candidate_groups(
    resources: list[dict[str, Any]],
    resource_relations: list[dict[str, Any]],
) -> list[tuple[list[str], dict[str, Any] | None]]:
    """Construct the uncapped pair/singleton groups.

    A-B and B-C evidence must never silently become an A-B-C task. The external
    AI can inspect the graph and source objects; OWG keeps each asserted
    association tied to the exact pair of resources that supports it.
    """
    refs = [str(item.get("resource_ref") or "") for item in resources if item.get("resource_ref")]
    paired_refs: set[str] = set()
    groups: list[tuple[list[str], dict[str, Any] | None]] = []
    seen_pairs: set[tuple[str, str]] = set()

    for relation in resource_relations:
        if not relation.get("_merge_candidate"):
            continue
        left = str(relation.get("left_resource_ref") or "")
        right = str(relation.get("right_resource_ref") or "")
        if left not in refs or right not in refs or left == right:
            continue
        pair = tuple(sorted((left, right)))
        if pair in seen_pairs:
            continue
        seen_pairs.add(pair)
        paired_refs.update(pair)
        groups.append(([left, right], relation))

    for ref in refs:
        if ref not in paired_refs:
            groups.append(([ref], None))

    return groups


def _visible_resource_relations(
    relations: list[dict[str, Any]],
    selected_groups: list[tuple[list[str], dict[str, Any] | None]],
) -> list[dict[str, Any]]:
    """Reserve graph edge slots for the selected pair candidates.

    Every pair candidate can be inspected in the returned graph without
    exceeding its existing relation budget. Preserve rank within the subset.
    """
    required = {
        (relation["left_resource_ref"], relation["right_resource_ref"])
        for _, relation in selected_groups if relation is not None
    }
    selected = {
        index for index, relation in enumerate(relations)
        if (relation["left_resource_ref"], relation["right_resource_ref"]) in required
    }
    for index in range(len(relations)):
        if len(selected) >= _MAX_RELATIONS:
            break
        selected.add(index)
    return [relations[index] for index in sorted(selected)]


def _visible_agent_relations(relations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Cover distinct resources and executions before filling by edge rank."""
    if len(relations) <= _MAX_RELATIONS:
        return relations
    remaining = list(range(len(relations)))
    selected: list[int] = []
    resources: set[str] = set()
    executions: set[str] = set()
    while remaining and len(selected) < _MAX_RELATIONS:
        def key(index):
            edge = relations[index]
            return (
                int(edge["resource_ref"] not in resources) + int(edge["execution_id"] not in executions),
                -index,
            )
        best = max(remaining, key=key)
        remaining.remove(best)
        selected.append(best)
        resources.add(relations[best]["resource_ref"])
        executions.add(relations[best]["execution_id"])
    return [relations[index] for index in sorted(selected)]


def _candidate_sets(
    resources: list[dict[str, Any]],
    resource_relations: list[dict[str, Any]],
    agent_relations: list[dict[str, Any]],
    *,
    groups: list[tuple[list[str], dict[str, Any] | None]] | None = None,
    selected_groups: list[tuple[list[str], dict[str, Any] | None]] | None = None,
    visible_agent_relations: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Return bounded candidates, preserving the original list contract."""
    if groups is None:
        groups = _candidate_groups(resources, resource_relations)
    candidates: list[dict[str, Any]] = []
    if selected_groups is None:
        selected_groups = _select_candidate_groups(groups)
    if visible_agent_relations is None:
        visible_agent_relations = _visible_agent_relations(agent_relations)
    for idx, (group, relation) in enumerate(selected_groups, start=1):
        matching_edges = [edge for edge in agent_relations if edge.get("resource_ref") in group]
        visible_edges = [edge for edge in visible_agent_relations if edge.get("resource_ref") in group]
        all_agent_ids = {str(edge["execution_id"]) for edge in matching_edges}
        attached_agents = sorted({str(edge["execution_id"]) for edge in visible_edges})
        agent_association_status = (
            "possible" if any(edge["association_status"] == "possible" for edge in visible_edges)
            else ("ambiguous" if visible_edges else "not_returned")
        )
        candidate: dict[str, Any] = {
            "candidate_id": f"continuity_candidate_{idx:02d}",
            "resource_refs": group,
            "agent_execution_ids": attached_agents,
            "agent_execution_ids_omitted_by_relation_limit": len(all_agent_ids - set(attached_agents)),
            "task_label": None,
            "task_identity_inferred": False,
            "association_status": (
                str(relation.get("association_status") or "possible")
                if relation is not None else (agent_association_status if attached_agents else "observed_resource")
            ),
            "proves_same_work": False,
        }
        if relation is not None:
            candidate["association_confidence"] = round(float(relation.get("confidence") or 0), 2)
            candidate["association_evidence"] = [{
                key: value for key, value in relation.items()
                if not key.startswith("_") and key in {
                    "left_resource_ref", "right_resource_ref", "relation", "confidence",
                    "association_status", "gap_seconds", "shared_context_terms", "evidence_event_ids",
                }
            }]
        candidates.append(candidate)
    return candidates


def build_continuity_context(
    recent_evidence: list[dict[str, Any]],
    agent_executions: list[dict[str, Any]] | None = None,
    *,
    max_resources: int = 12,
) -> dict[str, Any]:
    """Build a bounded continuity graph from already-authorized AI context."""
    max_resources = max(1, min(int(max_resources), 24))
    evidence = [item for item in recent_evidence if isinstance(item, dict)]
    rows, projection_counts = _resource_rows(evidence)
    resources = _summarize_resources(rows, max_resources)
    refs = {str(item.get("resource_ref") or "") for item in resources}
    internal = _resource_internal(rows, refs)
    resource_relations = _resource_relations(resources, internal)
    agents, agent_relations, agent_counts = _agent_relations(resources, internal, list(agent_executions or []))
    groups = _candidate_groups(resources, resource_relations)
    selected_groups = _select_candidate_groups(groups)
    visible_resource_edges = _visible_resource_relations(resource_relations, selected_groups)
    visible_agent_edges = _visible_agent_relations(agent_relations)
    candidates = _candidate_sets(
        resources, resource_relations, agent_relations, groups=groups,
        selected_groups=selected_groups, visible_agent_relations=visible_agent_edges,
    )
    candidate_count = len(groups)
    distinct_resource_count = len({row["pointer"]["resource_ref"] for row in rows})
    candidate_resource_refs = {ref for candidate in candidates for ref in candidate["resource_refs"]}

    observed_items: list[tuple[datetime, dict[str, Any]]] = []
    for resource in resources:
        when = _ts(resource.get("last_seen"))
        if when:
            observed_items.append((when, {
                "kind": "resource", "resource_ref": resource.get("resource_ref"),
                "observed_at": resource.get("last_seen"),
                "evidence_event_id": resource.get("last_seen_event_id"),
                "timestamp_basis": "latest_resource_observation",
            }))
    for agent in agents:
        interval = _agent_interval(agent)
        if interval is not None:
            _, when, basis = interval
            timestamp = agent.get("ended_at") if basis == "reported_start_and_end" else agent.get("started_at")
            observed_items.append((when, {
                "kind": "agent_run", "execution_id": agent.get("execution_id"),
                "observed_at": timestamp, "timestamp_basis": basis,
            }))
    last_observed = max(observed_items, key=lambda item: item[0])[1] if observed_items else None

    return {
        "resources": resources,
        "agent_runs": agents,
        "resource_relations": [{k: v for k, v in r.items() if not k.startswith("_")} for r in visible_resource_edges],
        "resource_agent_relations": visible_agent_edges,
        "candidates": candidates,
        "last_observed": last_observed,
        "unfinished_state": {
            "status": "unknown",
            "reason": "OpenWorkGraph observes activity and boundaries; it does not infer task completion from silence or recency.",
        },
        "coverage": {
            "recent_evidence_rows_considered": len(evidence),
            "resource_occurrences": len(rows),
            "distinct_stable_resources": len(resources),
            "agent_runs_considered": len(agents),
            **projection_counts,
            # Counts describe this authorized input only, not the full store.
            "distinct_stable_resources_in_input": distinct_resource_count,
            "resources_omitted_by_limit": distinct_resource_count - len(resources),
            # Keep the existing public coverage aliases for older consumers.
            "distinct_stable_resources_observed": distinct_resource_count,
            "resources_truncated": distinct_resource_count > len(resources),
            "older_resources_omitted": distinct_resource_count - len(resources),
            "returned_resources_with_conflicting_navigation": sum(
                resource.get("resolver_locator_status") == "conflicting_observations" for resource in resources
            ),
            "returned_resources_with_uncitable_navigation": sum(
                resource.get("resolver_locator_status") == "no_exact_event_citation" for resource in resources
            ),
            **agent_counts,
            "returned_agent_runs_without_valid_start": sum(_agent_interval(agent) is None for agent in agents),
            "resource_relations_omitted_by_limit": len(resource_relations) - len(visible_resource_edges),
            "resource_agent_relations_omitted_by_limit": len(agent_relations) - len(visible_agent_edges),
            "resources_with_returned_agent_relations": len({edge["resource_ref"] for edge in visible_agent_edges}),
            "agent_runs_with_returned_resource_relations": len({edge["execution_id"] for edge in visible_agent_edges}),
            "candidates_omitted_by_limit": candidate_count - len(candidates),
            "returned_resources_represented_in_candidates": len(candidate_resource_refs),
            "returned_resources_without_candidate": len(refs - candidate_resource_refs),
            "last_observed_scope": "returned_resource_and_agent_observations_only",
            "graph_is_complete_history": False,
        },
        "association_contract": {
            "stable_pointer_identity_is_observed": True,
            "same_task_identity_is_observed": False,
            "temporal_proximity_proves_same_work": False,
            "candidate_sets_are_derived": True,
            "candidate_associations_are_pairwise_nontransitive": True,
            "task_names_are_not_generated": True,
            "ask_when_ambiguous": True,
            "recommended_next_step": "Use authorized source-system connectors to inspect candidate resources before acting.",
        },
        "authoritative": False,
        "derived": True,
        "purpose": "cross_app_and_cross_agent_work_continuity",
        **({"omitted_resources_guidance": (
            f"{distinct_resource_count - len(resources)} older observed resource(s) are not listed here. "
            "Page get_workflow_trace without a query, or use search_work, before concluding "
            "that earlier work did not involve another resource."
        )} if distinct_resource_count > len(resources) else {}),
    }


__all__ = ["build_continuity_context", "extract_resource_pointers"]
