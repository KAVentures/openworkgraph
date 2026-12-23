from __future__ import annotations

"""Explicit presentation privacy pipeline.

Production code imports this module directly. The individual policy modules remain
small, testable transforms; they no longer depend on import order or mutate each
other's module globals.
"""

import os
import re
from typing import Any

from . import presentation as _presentation
from . import first_name_policy, mail_row_policy, typed_privacy_policy, mail_subject_policy
from .contextual_redaction import ORGANIZATIONS


class _PolicyView:
    """Read-through view with the v0.40 conservative person-context overrides."""

    CUE_RE = typed_privacy_policy._PATIENT_CUE_RE

    def __getattr__(self, name: str) -> Any:
        return getattr(_presentation, name)

    def _contains_name_sensitive_context(self, _value: Any) -> bool:
        return False

    def _embedded_name_spans(self, _text: str) -> list[tuple[int, int, str]]:
        return []

    def _redact_email_title_segments(self, text: str, *, owner_aliases: dict[str, str]) -> str:
        return text

    def _registry_alias_should_redact(self, value: str) -> bool:
        words = _presentation._name_words(value)
        if not words:
            return False
        return not any(
            word.strip(".'’-_").casefold() in _LEARNING_NON_NAME_WORDS
            for word in words
        )


# Identity learning must be stricter than display-time recognition. Bare "to",
# "with", "message" and "call" are common workflow language and can permanently
# teach status/team labels as people. These cues remain available only in forms
# that strongly imply a person.
_STRONG_IDENTITY_CUE_RE = re.compile(
    r"\b(?:"
    r"reply\s+to|email\s+to|message\s+to|message\s+from|email\s+from|"
    r"from|cc|bcc|sender|recipient|"
    r"meeting\s+with|call\s+with|assigned\s+to|"
    r"owner|contact|participant|attendee|assignee"
    r")\s*[:\-]?\s+",
    re.IGNORECASE,
)

_LEARNING_NON_NAME_WORDS = set(_presentation.NON_NAME_WORDS) | set(ORGANIZATIONS) | {
    "team", "group", "department", "progress", "done", "backlog", "board",
    "queue", "sprint", "legal", "finance", "support", "review", "todo", "do",
    # Organization-like display names commonly appear before shared inbox or
    # account email addresses. They are not strong enough evidence to persist a
    # person identity, because one mistaken learned alias contaminates later AI
    # context across unrelated titles.
    "acme", "logistics", "cars", "automotive", "motors", "technologies", "technology",
    "tech", "solutions", "services", "systems", "consulting", "healthcare", "health",
    "energy", "bank", "capital", "partners", "ventures", "labs", "studio", "agency",
    "company", "corporation", "foundation", "institute", "university", "hospital",
}


class _IdentityLearningView(_PolicyView):
    # Ingest-time learning uses only strong person cues plus the email/name
    # evidence handled by first_name_policy itself.
    CUE_RE = _STRONG_IDENTITY_CUE_RE
    NON_NAME_WORDS = _LEARNING_NON_NAME_WORDS

    def _looks_like_person_name(self, value: str, *, allow_single: bool = False) -> bool:
        """Apply learning-only vocabulary before the base title-case heuristic.

        The base helper closes over presentation.NON_NAME_WORDS, so merely exposing
        a stricter NON_NAME_WORDS attribute on this view is not enough. Check each
        candidate word here before delegating to the existing heuristic.
        """
        words = _presentation._name_words(value)
        for word in words:
            bare = word.strip(".'’-_").casefold()
            if bare in self.NON_NAME_WORDS:
                return False
        return _presentation._looks_like_person_name(value, allow_single=allow_single)

    def _tail_name_candidate(self, value: str) -> tuple[str, str]:
        """Reuse parsing, but reject display names the learning policy distrusts."""
        prefix, candidate = _presentation._tail_name_candidate(value)
        if candidate and not self._looks_like_person_name(candidate, allow_single=True):
            return str(value or ""), ""
        return prefix, candidate


_VIEW = _PolicyView()
_LEARNING_VIEW = _IdentityLearningView()

# Read-only display pipeline. It can use aliases already learned on write paths,
# but never persists new registry state while serving a GET.
_redactor = first_name_policy.build_redactor(_VIEW, persist_registry=False)
_redactor = mail_row_policy.wrap_redactor(_redactor, _VIEW)
_redactor = typed_privacy_policy.wrap_redactor(_redactor, _VIEW)
_redactor = mail_subject_policy.wrap_redactor(_redactor, _VIEW)

# Ingest-time learner persists only hashed aliases/tokens from strong evidence.
_identity_learner = first_name_policy.build_redactor(_LEARNING_VIEW, persist_registry=True)


def _chmod_private(path) -> None:
    try:
        if path.exists():
            os.chmod(path, 0o600)
    except Exception:
        # Windows ACLs/packaged environments may not expose POSIX chmod semantics.
        # Privacy initialization must never prevent OpenWorkGraph from starting.
        pass


def initialize_privacy_state() -> None:
    """Create/load installation-local privacy state during startup, never on GET."""
    _presentation._local_key()
    data_dir = _presentation._data_dir()
    _chmod_private(data_dir / ".display_redaction_key")
    _chmod_private(data_dir / ".presentation_people.json")


def reset_persistent_identities() -> bool:
    """Delete only learned person aliases; captured workflow evidence is untouched."""
    first_name_policy.clear_memory_registry(_presentation)
    path = _presentation._people_registry_path()
    try:
        lock = getattr(_presentation, "_REGISTRY_LOCK", None)
        if lock is None:
            existed = path.exists()
            path.unlink(missing_ok=True)
            return existed
        with lock:
            existed = path.exists()
            path.unlink(missing_ok=True)
            return existed
    except Exception:
        return False


def _protect_disclosed_evidence(value: Any) -> Any:
    """Apply non-optional exclusions before any configurable redaction."""
    from shared.core.personal_chat_privacy import suppress_personal_chat_evidence
    from shared.core.private_browsing import suppress_private_browsing

    return summarize_pointer_trajectories(
        suppress_private_browsing(suppress_personal_chat_evidence(value))
    )


_SHA256_RE = re.compile(r"[0-9a-f]{64}")


def is_digest_field(field: Any, value: Any) -> bool:
    """A SHA-256 in a field that says so, such as content_sha256.

    About 1 in 175 digests contains a run of digits that looks like a card or
    personal number. Masking part of one makes the record it identifies unusable
    and protects nothing.
    """
    return (isinstance(field, str) and field.casefold().endswith("sha256")
            and isinstance(value, str) and _SHA256_RE.fullmatch(value) is not None)


class _Digest:
    """Carries a digest through the text redactors, which only rewrite strings."""
    __slots__ = ("value",)

    def __init__(self, value: str):
        self.value = value


def _set_digests_aside(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _Digest(v) if is_digest_field(k, v) else _set_digests_aside(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(_set_digests_aside(v) for v in value) if type(value) in (list, tuple) else value
    return value


def _restore_digests(value: Any) -> Any:
    if isinstance(value, _Digest):
        return value.value
    if isinstance(value, dict):
        return {k: _restore_digests(v) for k, v in value.items()}
    if type(value) in (list, tuple):
        return type(value)(_restore_digests(v) for v in value)
    return value


def redact_for_display_now(value: Any) -> Any:
    """Apply the presentation pipeline unconditionally (also used by contextual export redaction)."""
    return _restore_digests(_redactor(_protect_disclosed_evidence(_set_digests_aside(value))))


def summarize_pointer_trajectories(value: Any) -> Any:
    """Replace raw pointer coordinates with a count and duration in shared or displayed evidence (#634).

    Sampled trajectories are recorded only at Full fidelity and stay in local
    storage; agents, MCP and exports see a summary unless a future, separately
    authorized export asks for the raw points.
    """
    if isinstance(value, dict):
        out = {k: summarize_pointer_trajectories(v) for k, v in value.items()}
        meta = out.get("metadata")
        if isinstance(meta, dict) and isinstance(meta.get("points"), (list, tuple)) and (
                str(out.get("event_type") or "").endswith("pointer_trajectory") or meta.get("action") == "pointer_trajectory"):
            points = meta["points"]
            last = points[-1] if points and isinstance(points[-1], (list, tuple)) and points[-1] else [0]
            summary = {k: v for k, v in meta.items() if k != "points"}
            summary.update(point_count=len(points), duration_ms=last[0] if isinstance(last[0], (int, float)) else None,
                           raw_points_shared=False)
            out["metadata"] = summary
        return out
    if isinstance(value, list):
        return [summarize_pointer_trajectories(v) for v in value]
    if isinstance(value, tuple):
        return tuple(summarize_pointer_trajectories(v) for v in value)
    return value


def redact_for_display(value: Any) -> Any:
    value = _protect_disclosed_evidence(value)
    # AI-context requests (MCP) are redacted once, for the whole response, by
    # server.ai_context according to the effective detail level. Redacting here
    # too would make "Full" impossible and double-process every string.
    from .ai_context import ai_request_active

    if ai_request_active():
        return value
    return _redactor(value)


def learn_persistent_identities(value: Any) -> None:
    """Persist high-confidence identity aliases from newly ingested evidence."""
    _identity_learner(value)
