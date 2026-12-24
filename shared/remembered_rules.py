"""One rule the person asked their AI to remember, kept in the reviewed-knowledge store.

A correction such as "check the PO number first" should not need a whole written procedure. A rule joins an
existing reviewed procedure, or a small record of its own for a topic. It is never inferred from captured work.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from pydantic import BaseModel, Field, StrictBool, StrictInt

from .workflow_knowledge import KnowledgeStore, KnowledgeWrite

RULES_ONLY = "Rules the person asked their AI apps to remember. No procedure has been written for this topic."
ALWAYS_ID, ALWAYS_TITLE = "rules-always", "Always"


class RuleWrite(BaseModel):
    rule: str = Field(default="", max_length=500)
    topic: str = Field(default="", max_length=120)
    workflow_id: str = Field(default="", pattern=r"^[a-zA-Z0-9_-]{0,80}$")
    source_client: str = Field(min_length=1, max_length=120)
    replaces_rule: StrictInt | None = Field(default=None, ge=1, le=40)
    expected_revision: StrictInt | None = Field(default=None, ge=1)
    user_confirmed: StrictBool = False


def topic_id(topic: str) -> str:
    """The same record for the same topic, whatever its capitals and punctuation."""
    folded = " ".join(topic.casefold().split())
    if not folded:
        return ALWAYS_ID
    slug = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")
    # Letters outside a-z, or a long topic, would otherwise make different topics share one record.
    if not slug or not folded.isascii() or len(slug) > 50 or f"rules-{slug}" == ALWAYS_ID:
        slug = f"{slug[:50].strip('-')}-{hashlib.sha256(folded.encode()).hexdigest()[:8]}".strip("-")
    return f"rules-{slug}"


def save_rule(store: KnowledgeStore, owner: str, request: RuleWrite) -> dict[str, Any]:
    rule, topic = " ".join(request.rule.split()), " ".join(request.topic.split())
    if not request.user_confirmed:
        raise ValueError("Show the person the exact rule and ask whether to remember it before saving")
    if not rule and request.replaces_rule is None:
        raise ValueError("Give the rule to remember")
    if request.workflow_id and topic:
        raise ValueError("Give a workflow_id or a topic, not both")
    workflow_id = request.workflow_id or topic_id(topic)
    store.initialize()
    with store.db.connect() as conn:
        row = store.db._execute(conn, "SELECT revision, payload FROM workflow_knowledge WHERE owner = ? AND workflow_id = ? "
                                "ORDER BY revision DESC LIMIT 1", (owner, workflow_id)).fetchone()
        if row is None and (request.workflow_id or request.replaces_rule is not None):
            raise ValueError("Nothing is saved under that workflow or topic")
        revision = int(row[0]) if row else 0
        current = json.loads(row[1]) if row else {
            "title": topic or ALWAYS_TITLE, "procedure": RULES_ONLY, "decision_rules": []}
        if current.get("process_model") or current.get("execution_grouping"):
            raise ValueError("That workflow is edited in the dashboard; save the rule under a topic instead")
        if request.expected_revision is not None and request.expected_revision != revision:
            raise ValueError("The saved rules changed; read them again before changing one")
        rules = list(current.get("decision_rules") or [])
        rules_only = current.get("procedure") == RULES_ONLY
        if request.replaces_rule is not None:
            if request.expected_revision is None:
                raise ValueError("Give the revision the rule number was read from as expected_revision")
            if request.replaces_rule > len(rules):
                raise ValueError("There is no rule with that number")
            rules[request.replaces_rule - 1:request.replaces_rule] = [rule] if rule else []
        elif rule.casefold() in {str(item).casefold() for item in rules}:
            return _answer("already_saved", workflow_id, current["title"], revision, len(rules))
        elif len(rules) >= 40:
            raise ValueError("This topic already has 40 rules; combine or remove some first")
        else:
            rules.append(rule)
        if not rules and rules_only:
            store.db._execute(conn, "DELETE FROM workflow_knowledge WHERE owner = ? AND workflow_id = ?", (owner, workflow_id))
            return _answer("removed", workflow_id, current["title"], 0, 0)
        saved = store.save_in_transaction(conn, owner, KnowledgeWrite(
            workflow_id=workflow_id, title=current["title"], procedure=current["procedure"], decision_rules=rules,
            source_client=request.source_client, expected_revision=revision, user_confirmed=True,
            **{key: current.get(key) or [] for key in ("user_explanations", "unresolved_questions", "evidence_refs")}))
        if rules_only and request.replaces_rule is not None:
            # A withdrawn rule should not live on in an older version. Written procedures keep their history.
            store.db._execute(conn, "DELETE FROM workflow_knowledge WHERE owner = ? AND workflow_id = ? AND revision < ?",
                              (owner, workflow_id, saved["revision"]))
    status = "saved" if request.replaces_rule is None else "replaced" if rule else "removed"
    return {**_answer(status, workflow_id, current["title"], saved["revision"], len(rules)),
            **({"earlier_versions_keep_the_old_text": True} if request.replaces_rule and not rules_only else {})}


# The other rules are left out: only a read applies the detail level the person chose for AI apps.
def _answer(status: str, workflow_id: str, title: str, revision: int, count: int) -> dict[str, Any]:
    return {"status": status, "workflow_id": workflow_id, "applies_to": title, "revision": revision, "rules_saved_here": count,
            "observed_evidence": False, "organization_policy": False, "execution_authorization": False}


__all__ = ["ALWAYS_ID", "RULES_ONLY", "RuleWrite", "save_rule", "topic_id"]
