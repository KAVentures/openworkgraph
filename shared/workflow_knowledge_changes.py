"""What changed between reviewed workflow knowledge revisions, so no rule or policy change is silent.

Knowledge is appended as numbered revisions. Reading only the latest revision hides that a decision rule was
removed or a step's rule text was rewritten. ``revision_diff`` compares two stored payloads field by field and
marks ``policy_relevant`` whenever a decision rule, unresolved question, business rule, review condition or
transition changed, so a reviewer or an AI client can ask the person to confirm exactly that change.

Pure functions over stored payloads; no evidence is read and nothing is inferred.
"""
from __future__ import annotations

from typing import Any

_TEXT_LISTS = ("decision_rules", "unresolved_questions", "user_explanations", "evidence_refs")
_POLICY_LISTS = {"decision_rules", "unresolved_questions"}


def _list_change(old: list[Any], new: list[Any]) -> dict[str, list[Any]] | None:
    old_set = [x for x in old if x not in new]
    new_set = [x for x in new if x not in old]
    return {"removed": old_set, "added": new_set} if old_set or new_set else None


def _by_id(items: Any, key: str = "id") -> dict[str, dict[str, Any]]:
    return {str(item.get(key)): item for item in items or [] if isinstance(item, dict) and item.get(key) is not None}


def _keyed_change(old: Any, new: Any, fields: tuple[str, ...], key: str = "id") -> dict[str, Any] | None:
    a, b = _by_id(old, key), _by_id(new, key)
    changed = []
    for ident in sorted(set(a) & set(b)):
        diffs = {f: {"from": a[ident].get(f), "to": b[ident].get(f)} for f in fields if a[ident].get(f) != b[ident].get(f)}
        if diffs:
            changed.append({key: ident, **diffs})
    out = {"removed": sorted(set(a) - set(b)), "added": sorted(set(b) - set(a)), "changed": changed}
    return out if any(out.values()) else None


def _transitions(model: dict[str, Any]) -> list[str]:
    return sorted(f"{t.get('source')}->{t.get('target')}" + (f" [{t.get('rule_id')}]" if t.get("rule_id") else "")
                  for t in model.get("transitions") or [] if isinstance(t, dict))


def _model_change(old: dict[str, Any] | None, new: dict[str, Any] | None) -> dict[str, Any] | None:
    if not old and not new:
        return None
    if not old or not new:
        return {"process_model": "added" if new else "removed"}
    out: dict[str, Any] = {}
    for field in ("goal", "owner_label", "baseline_path"):
        if old.get(field) != new.get(field):
            out[field] = {"from": old.get(field), "to": new.get(field)}
    for name, fields in (("activities", ("label", "kind", "implementation", "responsibility_label")),
                         ("business_rules", ("text", "user_confirmed"))):
        found = _keyed_change(old.get(name), new.get(name), fields)
        if found:
            out[name] = found
    transitions = _list_change(_transitions(old), _transitions(new))
    if transitions:
        out["transitions"] = transitions
    conditions = _list_change(
        sorted(f"{c.get('activity_id')}|{c.get('kind')}|{c.get('condition_label')}|{c.get('response')}"
               for c in old.get("manual_review_conditions") or [] if isinstance(c, dict)),
        sorted(f"{c.get('activity_id')}|{c.get('kind')}|{c.get('condition_label')}|{c.get('response')}"
               for c in new.get("manual_review_conditions") or [] if isinstance(c, dict)))
    if conditions:
        out["manual_review_conditions"] = conditions
    return out or None


def revision_diff(older: dict[str, Any], newer: dict[str, Any]) -> dict[str, Any]:
    changes: dict[str, Any] = {}
    for field in ("title", "source_client"):
        if older.get(field) != newer.get(field):
            changes[field] = {"from": older.get(field), "to": newer.get(field)}
    if older.get("procedure") != newer.get("procedure"):
        changes["procedure"] = {"changed": True, "length_from": len(older.get("procedure") or ""),
                                "length_to": len(newer.get("procedure") or "")}
    for field in _TEXT_LISTS:
        found = _list_change(list(older.get(field) or []), list(newer.get(field) or []))
        if found:
            changes[field] = found
    model = _model_change(older.get("process_model"), newer.get("process_model"))
    if model:
        changes["process_model"] = model
    if (older.get("execution_grouping") or None) != (newer.get("execution_grouping") or None):
        changes["execution_grouping"] = {"changed": True}
    policy = bool(set(changes) & _POLICY_LISTS) or bool(
        model and (set(model) & {"business_rules", "transitions", "manual_review_conditions", "process_model"}))
    return {
        "from_revision": older.get("revision"), "to_revision": newer.get("revision"),
        "from_saved_at": older.get("saved_at"), "to_saved_at": newer.get("saved_at"),
        "from_sha256": older.get("content_sha256"), "to_sha256": newer.get("content_sha256"),
        "unchanged": not changes,
        "policy_relevant": policy,
        "changes": changes,
    }


def change_history(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Diffs between consecutive revisions, newest first. ``records`` may be in any order."""
    ordered = sorted((r for r in records if isinstance(r.get("revision"), int)), key=lambda r: r["revision"])
    return [revision_diff(a, b) for a, b in zip(ordered, ordered[1:])][::-1]


__all__ = ["revision_diff", "change_history"]
