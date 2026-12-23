"""The continuity overview: button words link nothing, and the compact form repeats nothing and hides nothing."""
import json

from mcp_server.continuity import build_continuity_context
from mcp_server.continuity_compact import compact_continuity


def _row(number, title, label="", provider="gmail", kind="thread_locator"):
    return {"event_id": f"e{number}", "observed_at": f"2026-12-23T10:{number:02d}:00+00:00", "window_title": title,
            "app": "Chrome", "target_label": label,
            "metadata": {"resource_reference": {"provider": provider, "resource_kind": kind, "host": "example.invalid",
                                                "resource_ref": f"owg:r:{number:032x}", "resolution": "observed"}}}


def _terms(graph):
    return [link.get("shared_context_terms") for link in graph["resource_relations"]]


def test_button_words_do_not_link_two_items():
    graph = build_continuity_context([_row(1, "Budget - Gmail", "Open email"), _row(2, "Hiring - Gmail", "Open file")])
    assert len(graph["resources"]) == 2 and not any(_terms(graph))


def test_a_shared_name_still_links_and_swedish_words_stay_whole():
    graph = build_continuity_context([_row(1, "Förnyelse Åkerlund"), _row(2, "Offert Åkerlund", "Öppna")])
    assert ["åkerlund"] in _terms(graph)


def test_compact_is_shorter_and_keeps_every_resource_and_link():
    graph = build_continuity_context([_row(n, f"Zebracorn plan {n}") for n in range(1, 6)])
    graph["resumption"] = {"candidates": [], "candidates_total": 0, "observed_case_groups_truncated": False,
                           "server_snapshot_confirmed": False,
                           "observed_case_groups": [{"assignment_status": "independent_resource"},
                                                    {"assignment_status": "observed", "resource_count": 2}]}
    before = json.dumps(graph)
    small = compact_continuity(graph)
    assert json.dumps(graph) == before  # the full form is untouched
    assert len(json.dumps(small)) < 0.7 * len(before)
    assert [r["resource_ref"] for r in small["resources"]] == [r["resource_ref"] for r in graph["resources"]]
    linked = {tuple(item["resource_refs"]) for item in small["candidates"]} | {
        (link["left_resource_ref"], link["right_resource_ref"]) for link in small["resource_relations"]}
    for link in graph["resource_relations"]:
        assert any({link["left_resource_ref"], link["right_resource_ref"]} <= set(refs) for refs in linked)
    assert all(len(item["resource_refs"]) > 1 for item in small["candidates"])
    assert small["resumption"]["ungrouped_resources"] == 1
    assert small["resumption"]["observed_case_groups"] == [{"assignment_status": "observed", "resource_count": 2}]
    assert small["resumption"]["server_snapshot_confirmed"] is False  # a real "no" is never dropped


def test_what_was_cut_off_is_always_said():
    graph = build_continuity_context([_row(n, f"Item {n}") for n in range(1, 6)], max_resources=2)
    small = compact_continuity(graph)["coverage"]
    assert small["resources_truncated"] is True and small["resources_omitted_by_limit"] == 3
