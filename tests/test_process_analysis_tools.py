"""The two always-listed process analysis tools: what they say, refuse and pass on."""
import asyncio
import json

import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from mcp_server.process_analysis_tools import register_process_analysis_tools


class _Core:
    @staticmethod
    def _begin(_name):
        return None

    @staticmethod
    def _finish(_name, value):
        return value


class _Runtime:
    core = _Core()

    def __init__(self):
        self.access, self.logs, self.calls = True, [], []

    def authorize_tool(self, _name):
        if not self.access:
            raise ToolError("AI access is off")

    def secure_get(self, path, params=None):
        self.authorize_tool(path)
        self.calls.append((path, params))
        return {"logs": self.logs} if path.endswith("/logs") else {"answer": "from the app"}


@pytest.fixture
def runtime():
    return _Runtime()


@pytest.fixture
def ask(runtime):
    mcp = MCPServer("test")
    register_process_analysis_tools(mcp, runtime)

    def call(tool, **arguments):
        return asyncio.run(mcp.call_tool(tool, arguments)).structured_content
    return call


def test_without_a_shared_log_it_says_how_the_person_can_share_one(ask, runtime):
    answer = ask("list_process_analyses")
    assert answer["shared_logs"] == [] and "Share with AI agents" in answer["next"]
    assert len(answer["analyses"]) >= 60 and all(answer["analyses"].values())
    runtime.logs = [{"log_id": "log_0123456789abcdef"}]
    answer = ask("list_process_analyses")
    assert answer["shared_logs"] == runtime.logs and "default_case_notion" in answer["next"]


def test_one_analysis_is_described_in_full(ask):
    answer = ask("list_process_analyses", analysis="get_process_root_cause")
    assert "outcome" in answer["arguments"]["required"] and answer["case_filter_guide"]
    with pytest.raises(ToolError, match="Unknown analysis"):
        ask("list_process_analyses", analysis="nope")


def test_an_analysis_runs_with_the_checks_of_the_tool_itself(ask, runtime):
    log = "log_0123456789abcdef"
    assert ask("run_process_analysis", analysis="get_process_brief", arguments={"log_id": log})["answer"] == "from the app"
    assert log in runtime.calls[-1][0]
    with pytest.raises(ToolError, match="log"):
        ask("run_process_analysis", analysis="get_process_brief", arguments={"log_id": "../../secrets"})
    runtime.access = False
    for tool, given in (("list_process_analyses", {}), ("list_process_analyses", {"analysis": "get_process_brief"}),
                        ("run_process_analysis", {"analysis": "get_process_brief", "arguments": {"log_id": log}})):
        with pytest.raises(ToolError, match="AI access is off"):
            ask(tool, **given)


def test_a_mistake_in_the_arguments_is_explained_in_plain_words(ask, runtime):
    log = "log_0123456789abcdef"
    for arguments, expected in (({"log": log}, "Unknown arguments: log"), ({"log_id": log}, "also needs: outcome"),
                                ({"log_id": log, "outcome": ["slow"]}, "outcome: ")):
        with pytest.raises(ToolError) as caught:
            ask("run_process_analysis", analysis="get_process_root_cause", arguments=arguments)
        text = str(caught.value)
        assert expected in text and "validation error" not in text and "http" not in text
    assert runtime.calls == []


def test_a_tool_that_changes_something_cannot_be_reached(ask):
    listed = json.dumps(ask("list_process_analyses"))
    assert "tag_process_cases" not in listed
    with pytest.raises(ToolError, match="not read-only"):
        ask("run_process_analysis", analysis="tag_process_cases", arguments={})
