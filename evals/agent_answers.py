"""Ask OpenWorkGraph what a connected AI agent would ask, about invented work with known answers.

    python -m evals.agent_answers [--save DIRECTORY]

It starts the real local app with an empty, temporary data folder, loads ``simulated_workplace`` the way the
recorder does, answers the AI access question for that copy only, connects over MCP and scores the answers. The second half
runs the process analyses on the built-in synthetic order-to-cash log. Nothing of yours is read or changed.

A pass means that the tools return the right evidence. It does not show that OpenWorkGraph helps real people.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from evals.simulated_workplace import LEADS, PRIVATE_EMAIL, PRIVATE_PHONE, SUPPLIERS, UNFINISHED, build

ROOT = Path(__file__).resolve().parents[1]
STARTUP_SECONDS = 90


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class _App:
    """The local app on a temporary data folder."""

    def __init__(self, folder: Path, now: datetime):
        self.folder, self.bootstrap = folder, secrets.token_urlsafe(16)
        self.url = f"http://127.0.0.1:{_free_port()}"
        for name in ("data", "auth"):
            (folder / name).mkdir(mode=0o700)
        self.env = {**os.environ, "WORKFLOW_OBSERVER_DATA": str(folder / "data"),
                    "WORKFLOW_OBSERVER_AUTH_DIR": str(folder / "auth"), "WORKFLOW_OBSERVER_API": self.url,
                    "WORKFLOW_OBSERVER_DASHBOARD_BOOTSTRAP": self.bootstrap,
                    "WORKFLOW_OBSERVER_RUN_STARTED_AT": (now - timedelta(hours=3, minutes=5)).isoformat(),
                    "PYTHONPATH": str(ROOT), "WORKFLOW_OBSERVER_NO_BROWSER": "1", "PYTHONIOENCODING": "utf-8", "NO_PROXY": "*"}
        self._open = urllib.request.build_opener(urllib.request.ProxyHandler({})).open

    def __enter__(self) -> "_App":
        self._log = open(self.folder / "app.log", "w", encoding="utf-8")
        self._process = subprocess.Popen(
            [sys.executable, "-m", "server.enterprise_runner", "--host", "127.0.0.1", "--port", self.url.rsplit(":", 1)[1]],
            cwd=ROOT, env=self.env, stdout=self._log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + STARTUP_SECONDS
            while True:
                try:
                    self.call("GET", "/health")
                    break
                except OSError:
                    if self._process.poll() is not None or time.monotonic() > deadline:
                        raise RuntimeError("the local app did not start: "
                                           + (self.folder / "app.log").read_text(encoding="utf-8")[-2000:]) from None
                    time.sleep(0.25)
            session = self.call("POST", "/v1/dashboard-session", {"bootstrap": self.bootstrap})["session"]
            self.dashboard = {"Authorization": f"OWG-Session {session}"}
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_: Any) -> None:
        self._process.terminate()
        try:
            self._process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()
        self._log.close()

    def python(self, code: str, given: Any = None) -> Any:
        """Run code against this copy's data in its own process, so this one never opens the user's folder."""
        done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=self.env, input=json.dumps(given),
                              capture_output=True, text=True, encoding="utf-8", timeout=120)
        if done.returncode:
            raise RuntimeError(done.stderr[-2000:])
        return json.loads(done.stdout.strip().splitlines()[-1])

    def call(self, method: str, path: str, body: Any = None, headers: dict[str, str] | None = None) -> Any:
        request = urllib.request.Request(
            self.url + path, method=method, data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with self._open(request, timeout=60) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"{method} {path}: {exc.code} {exc.read()[:500]!r}") from None


def _load(app: _App, now: datetime) -> dict[str, Any]:
    from shared.core.resource_references import normalize_resource_reference

    def reference(provider: str, kind: str, host: str, locator: str) -> dict[str, Any]:
        return normalize_resource_reference({"provider": provider, "resource_kind": kind, "host": host,
                                             "resolver_locator": locator}, include_locator=False)

    work = build(now, reference)
    token = app.python("import json\nfrom server.local_auth import ensure_api_token\nprint(json.dumps(ensure_api_token()))")
    stored = sum(app.call("POST", "/v1/events", {"events": work.events[start:start + 200]},
                          {"Authorization": f"Bearer {token}"})["inserted"] for start in range(0, len(work.events), 200))
    app.python("import json, sys\nfrom server.agent_ingest import ingest_agent_payloads\n"
               "print(json.dumps(ingest_agent_payloads(json.load(sys.stdin)), default=str))", work.agent_events)
    return {**work.truth, "stored": stored}


class _Agent:
    def __init__(self, session: Any, save: Path | None):
        self._session, self._save, self.everything = session, save, []

    async def ask(self, tool: str, _label: str | None = None, **arguments: Any) -> dict[str, Any]:
        answer = await self._session.call_tool(tool, arguments)
        text = "".join(part.text for part in answer.content if hasattr(part, "text"))
        self.everything.append(text)
        if self._save is not None:
            (self._save / f"{len(self.everything):02d}-{_label or tool}.json").write_text(text, encoding="utf-8")
        return {"error": text} if answer.is_error else json.loads(text)

    async def analyse(self, analysis: str, log_id: str, **arguments: Any) -> dict[str, Any]:
        return await self.ask("run_process_analysis", analysis, analysis=analysis,
                              arguments={"log_id": log_id, **arguments})


def _arguments(log_id: str, slow_case: str, other_case: str) -> dict[str, dict[str, Any]]:
    """Real questions for the analyses that need more than a log. They follow each order through the sample log."""
    europe, america = {"attribute": "region=EMEA"}, {"attribute": "region=AMER"}
    done = ["Receive payment"]
    return {
        "get_process_overview_for_cases": {"case_filter": europe},
        "compare_process_cohorts": {"first": europe, "second": america},
        "check_process_compliance": {"rules": [
            {"template": "precedence", "a": "Create order", "b": "Ship"},
            {"template": "response", "a": "Create invoice", "b": "Receive payment"}]},
        "get_process_root_cause": {"outcome": "contains_activity", "activity": "Put on credit hold"},
        "explain_process_case": {"case_id": slow_case},
        "simulate_process_scenario": {"scenario": {"label": "Fewer orders", "arrivals_per_hour": 0.05, "cases": 200}},
        "compare_process_scenarios": {"baseline": {"cases": 200}, "alternatives": [
            {"label": "Fewer", "arrivals_per_hour": 0.05}, {"label": "More", "arrivals_per_hour": 0.2}]},
        "estimate_process_automation_benefit": {"handling_minutes": [2, 5]},
        "get_process_costs": {"model": {"currency": "EUR", "default_activity_cost": 2}},
        "predict_open_process_cases": {"end_activities": done},
        "predict_next_process_activity": {"end_activities": done},
        "get_process_intervention_impact": {"intervention_at": "2026-04-15T00:00:00Z"},
        "preview_process_signal": {"rule": {"name": "Slow orders", "when": {
            "kind": "kpi", "metric": "median_throughput_seconds", "operator": "above", "threshold": 86400}}},
        "get_process_funnel": {"steps": ["Create order", "Ship", "Create invoice", "Receive payment"]},
        "get_process_due_dates": {"activity": "Receive payment", "due_days": 45},
        "align_process_case": {"case_id": slow_case},
        "compare_process_models": {"group_a": "region=EMEA", "group_b": "region=AMER"},
        "compare_process_cases": {"case_a": slow_case, "case_b": other_case},
        "get_process_activity_profile": {"activity": "Ship"},
        "get_process_breakdown": {"rows": "attribute:region"},
        "find_similar_process_cases": {"case_id": slow_case},
        "compare_process_logs": {"baseline_log_id": log_id, "comparison_log_id": log_id,
                                 "baseline_filter": europe, "comparison_filter": america,
                                 "baseline_case_type": "order", "comparison_case_type": "order"},
    }


# The sample has no reference model of the person's own, so this one can only explain what is missing.
_NEEDS_THE_PERSON = {"get_process_reference_deviations"}


def _titles(rows: list[dict[str, Any]]) -> list[str]:
    return [str(row.get("window_title") or "") for row in rows]


async def _connect(agent: _Agent, app: _App, check: Any) -> None:
    """A new install: the AI has no access, asks for it, and only the person can give it."""
    refused = await agent.ask("get_work_briefing")
    check("a new install refuses and names the way to ask", "ask_to_learn_how_i_work" in refused.get("error", ""), refused)
    asked = await agent.ask("ask_to_learn_how_i_work")
    check("asking works without access and changes nothing",
          asked.get("status") == "could_not_open_a_browser" and "code" not in asked
          and "error" in await agent.ask("get_work_briefing"), asked)
    # The browser is switched off here, so take the page's address the way the dashboard does, and answer yes.
    code = app.call("POST", "/v1/learning-access/open", {}, app.dashboard)["url"].split("#code=")[1]
    shown = app.call("POST", "/learning-access/question", {"code": code})
    app.call("POST", "/learning-access/answer", {"code": code, "allow": True})
    asked = await agent.ask("ask_to_learn_how_i_work")
    check("one yes from the person is all that setup needs", asked.get("status") == "allowed"
          and (await agent.ask("get_work_briefing"))["setup"] == {"complete": True, "the_person_can_change": []}, (shown, asked))


async def _first_day(agent: _Agent, truth: dict[str, Any], check: Any) -> None:
    """A newly connected AI that nobody taught anything."""
    brief = await agent.ask("get_work_briefing")
    jobs = brief.get("jobs") or []
    seen = {job["name"]: (job["times_seen"], [step["app"] for step in job["steps"]]) for job in jobs}
    check("an untaught AI is told exactly the two recurring jobs", len(jobs) == 2, seen or brief)
    for name, apps in (("invoice", ["Gmail", "sap.example-corp.com", "Microsoft Excel", "sap.example-corp.com", "Gmail"]),
                       ("lead", ["linkedin.com", "Salesforce", "Gmail", "Salesforce"])):
        planted = truth["workflow_counts"][name]
        check(f"the {name} job has the right steps in order, seen about the right number of times",
              any(found == apps and 0.7 * planted <= times <= 1.1 * planted for times, found in seen.values()), (planted, seen))
    invoice = next((job for job in jobs if "invoice" in job["name"]), {})
    rules = " ".join(item["rule"] for item in invoice.get("likely_rules") or [])
    check("the usual check before posting an invoice is noticed",
          "Before “Post invoice”" in rules and "“Search purchase order”" in rules, invoice.get("likely_rules"))
    check("posting and replying are marked as changing something, reading is not",
          [step["step"].split("“")[-1].strip("”") for step in invoice.get("steps") or [] if step.get("changes_something")]
          == ["Post invoice", "Send reply"], invoice.get("steps"))
    check("the approval that is only sometimes needed becomes a question",
          any("Approval question" in text for text in invoice.get("ask_the_person") or []), invoice.get("sometimes"))
    check("no single supplier or customer is taken for part of a job",
          not any(name in json.dumps(jobs) for name in (*SUPPLIERS, *LEADS)), jobs)
    check("the weekly report is known as regular work",
          [item["title"] for item in brief.get("regular_activities") or []] == ["Weekly cash report"], brief.get("regular_activities"))
    check("the unfinished proposal is the recent one-off work",
          [item["title"] for item in brief.get("recent_one_off_work") or []] == [UNFINISHED], brief.get("recent_one_off_work"))
    draft = (await agent.ask("get_goal_context", goal="Post the supplier invoice from Fabrikam")).get("drafted_procedure") or {}
    check("the draft comes with a matching task", draft.get("draft_id") and draft.get("draft_id") == invoice.get("draft_id"), draft)
    example = (invoice.get("examples") or [{}])[0]
    plain = await agent.ask("get_workflow_trace", since=example.get("since"), until=example.get("until"), detail="plain", scope="all")
    text = "\n".join(plain.get("recording", []))
    places = [text.find(part) for part in ("[Open invoice email]", "[Search purchase order]", "Invoice tracker.xlsx",
                                           "[Post invoice]", "[Send reply]")]
    check("the plain recording of one example shows every step in order", -1 not in places and places == sorted(places), text)
    other = await agent.ask("get_goal_context", goal="Continue the Contoso pricing proposal")
    check("another task does not get an unrelated draft", "drafted_procedure" not in other, other.get("drafted_procedure"))


async def _work_history(agent: _Agent, truth: dict[str, Any], check: Any) -> None:
    check("every recorded event is stored", truth["stored"] == truth["events"], f"{truth['stored']} of {truth['events']}")

    context = (await agent.ask("get_current_work_context")).get("continuity_context") or {}
    first = next(iter(context.get("resources") or []), {})
    check("'continue where I left off' starts with the unfinished proposal",
          truth["document"]["resource_ref"] == first.get("resource_ref"), first)
    joined = {tuple(item["shared_context_terms"]) for item in context.get("resource_relations") or []
              if item.get("shared_context_terms")}
    check("unrelated items are not joined by a linking word", not any("from" in terms for terms in joined), joined)

    found = await agent.ask("search_work", query="Contoso")
    rows = (found.get("trace") or {}).get("rows") or []
    check("search shows the newest match first", UNFINISHED in next(iter(_titles(rows)), ""), _titles(rows)[:3])

    goal = await agent.ask("get_goal_context", goal="Continue the Contoso pricing proposal")
    best = next(iter(goal.get("examples") or []), {})
    check("the goal finds the proposal", any(UNFINISHED in t for t in _titles(best.get("events") or [])), best.get("relevance"))

    repeated = (await agent.ask("find_repeated_workflows")).get("candidate_clusters") or []
    for name, surfaces in (("invoice", {"Gmail", "sap.example-corp.com", "Microsoft Excel"}),
                           ("lead", {"linkedin.com", "Salesforce", "Gmail"})):
        runs = max((item["run_count"] for item in repeated
                    if {step.split(" · ")[0] for step in item["core_steps"]} == surfaces), default=0)
        planted = truth["workflow_counts"][name]
        check(f"the {name} workflow is found with about the right count", 0.8 * planted <= runs <= 1.1 * planted,
              f"{runs} of {planted}")

    day = truth["days"][6]
    trace = await agent.ask("get_workflow_trace", since=f"{day}T00:00:00Z", until=f"{day}T23:59:59Z", scope="all")
    check("one day's trace covers the whole day",
          trace.get("total") == truth["events_per_day"][day] and trace["period_overview"]["covers_whole_period"],
          f"{trace.get('total')} of {truth['events_per_day'][day]}")

    runs = json.dumps(await agent.ask("get_agent_runs"))
    check("the agent run shows its failed step", ":error" in runs and '"failure_status": true' in runs)

    leaked = [value for value in (PRIVATE_EMAIL, PRIVATE_PHONE) if any(value in text for text in agent.everything)]
    contact = json.dumps(await agent.ask("search_work", query="Contact"))
    check("a private email address and phone number stay hidden",
          '"window_title": "Contact ' in contact and not leaked and PRIVATE_EMAIL not in contact and PRIVATE_PHONE not in contact, contact[:300])


async def _process_analyses(agent: _Agent, app: _App, check: Any) -> None:
    before = await agent.ask("list_process_analyses", "nothing-shared")
    check("with no shared log, the agent learns how the person can share one",
          before.get("shared_logs") == [] and "Share with AI agents" in before.get("next", ""))
    log_id = app.call("POST", "/v1/event-logs/sample", {},
                      {**app.dashboard, "X-OWG-Local-Storage-Confirmed": "true"})["log"]["log_id"]
    refused = await agent.analyse("get_process_brief", log_id)
    check("a log that is not shared is refused", "error" in refused, refused)
    app.call("POST", f"/v1/event-logs/{log_id}/agent-share", {"level": "cases"}, app.dashboard)

    listed = await agent.ask("list_process_analyses")
    check("the shared log is listed without a reconnect", [log["log_id"] for log in listed["shared_logs"]] == [log_id])
    unclear = []
    for name in _arguments("", "", ""):
        error = (await agent.analyse(name, log_id)).get("error", "")
        if error and ("validation error" in error or len(error) > 400):
            unclear.append(name)
    check("a missing argument is explained in plain words", not unclear, unclear)

    slowest = (await agent.analyse("get_slowest_process_cases", log_id, case_type="order"))["cases"]
    given = _arguments(log_id, slowest[0]["case_id"], slowest[1]["case_id"])
    unanswered = {}
    for name in sorted(set(listed["analyses"]) - _NEEDS_THE_PERSON):
        arguments = {"log_id": log_id, **given.get(name, {})}
        properties = (await agent.ask("list_process_analyses", analysis=name))["arguments"]["properties"]
        if "case_type" in properties:
            arguments["case_type"] = "order"
        if name == "compare_process_logs":
            del arguments["log_id"]
        answer = await agent.ask("run_process_analysis", name, analysis=name, arguments=arguments)
        if "error" in answer:
            unanswered[name] = answer["error"]
    check("every analysis answers a real question", not unanswered, unanswered)

    brief = await agent.analyse("get_process_brief", log_id)
    check("the briefing says which case type covers more of the process",
          "order" in brief.get("case_notion_note", ""), brief.get("case_notion_note"))
    slow = [item["title"] for item in (await agent.analyse("get_process_insights", log_id, case_type="order"))["findings"]]
    check("waiting for payment is the largest part of the time",
          "payment" in next((t for t in slow if "of all recorded case time" in t), "").lower(), slow[:3])
    # Picking is what slows down, so it shows per item; per order, the wait for payment hides it.
    items = [item["title"] for item in (await agent.analyse("get_process_insights", log_id, case_type="item"))["findings"]]
    check("the recent slowdown in picking is reported", any("Newer cases take" in title for title in items), items)
    rework = await agent.analyse("get_process_rework", log_id, case_type="order")
    changed = next((item for item in rework["activities"] if item["activity"] == "Change order"), {})
    share = changed.get("cases_with_activity", 0) / rework["cases"]
    check("about a fifth of orders are changed", 0.15 <= share <= 0.27, round(share, 3))
    stuck = await agent.analyse("get_stuck_process_cases", log_id, case_type="order")
    check("unpaid invoices show up as stuck orders", stuck["stuck_cases"] > 0, stuck["stuck_cases"])


async def _teach(agent: _Agent, correction: str, check: Any) -> None:
    before = await agent.ask("get_goal_context", goal="Post the supplier invoice from Fabrikam")
    check("nothing is claimed before the person taught anything", "saved_knowledge" not in before)
    given = {"rule": correction, "topic": "Supplier invoices", "source_client": "evaluation"}
    refused = await agent.ask("remember_rule", **given)
    check("a rule is not saved without the person's agreement", "error" in refused, refused)
    saved = await agent.ask("remember_rule", user_confirmed=True, **given)
    check("a confirmed correction is saved", saved.get("status") == "saved", saved)
    await agent.ask("remember_rule", user_confirmed=True, rule="Greet leads by first name.", topic="Sales outreach",
                    source_client="evaluation")


async def _taught(agent: _Agent, correction: str, check: Any) -> None:
    for name, answer in (("goal", await agent.ask("get_goal_context", goal="Post the supplier invoice from Fabrikam")),
                         ("current work", await agent.ask("get_current_work_context"))):
        known = answer.get("saved_knowledge") or {}
        check(f"a new conversation gets the correction with the {name}",
              correction in [item["rule"] for item in known.get("rules") or []], known)
    rules = (await agent.ask("get_goal_context", goal="Post the supplier invoice from Fabrikam"))["saved_knowledge"]
    check("a rule about something else is only listed by title",
          len(rules["rules"]) == 1 and [item["title"] for item in rules["other_saved"]] == ["Sales outreach"], rules)
    mine = rules["rules"][0]
    await agent.ask("remember_rule", rule="", workflow_id=mine["workflow_id"], replaces_rule=mine["number"],
                    expected_revision=mine["revision"], source_client="evaluation", user_confirmed=True)
    after = await agent.ask("get_goal_context", goal="Post the supplier invoice from Fabrikam")
    check("a withdrawn rule is gone", correction not in json.dumps(after), after.get("saved_knowledge"))


async def _earn_freedom(app: _App, agent: _Agent, check: Any) -> None:
    """The invoice job from draft to trusted: confirmed steps, accepted cases, and one correction."""
    async def job() -> dict[str, Any]:
        answer = await agent.ask("get_goal_context", goal="Post the supplier invoice from Fabrikam")
        return answer.get("drafted_procedure") or answer["saved_knowledge"]["procedures"][0]

    draft = await job()
    check("a new job starts at ask first", draft["freedom"]["level"] == "ask_first", draft["freedom"])
    mine = {"workflow_id": draft["draft_id"]}
    bare = await agent.ask("record_job_result", **mine, case="INV-A", result="unchanged")
    noted = await agent.ask("record_job_result", **mine, case="INV-A", result="unchanged", delivered="1,250.00 due 14 December",
                            where="Invoice INV-A")
    early = await agent.ask("record_job_result", **mine, case="INV-A", result="held_up")
    later = await agent.ask("look_at_earlier_results", **mine)
    check("an accepted case counts only after a later look", not bare["counted"] and "delivered" in bare["counts_after"]
          and not noted["counted"] and noted["unchanged_in_a_row"] == 0 and "error" in early and later["cases"] == [],
          (bare, noted, early, later))
    app.call("POST", "/v1/job-freedom/notes", {"on": False}, app.dashboard)
    for number in range(5):
        state = await agent.ask("record_job_result", **mine, case=f"INV-{number}", result="unchanged")
    early = await agent.ask("set_job_freedom", **mine, may_do_alone=True, user_confirmed=True)
    check("good cases alone do not let an AI act alone", "error" in early and not state["may_ask_to_do_it_alone"], (state, early))
    await agent.ask("save_workflow_knowledge", **mine, title=draft["name"], user_confirmed=True, source_client="evaluation",
                    procedure="\n".join(step["step"] for step in draft["steps"]))
    kept = await job()
    check("the record stays with the job after the person confirmed its steps",
          kept.get("workflow_id") == draft["draft_id"] and kept["freedom"]["unchanged_in_a_row"] == 5
          and kept["freedom"]["level"] == "ask_first", kept)
    await agent.ask("record_job_result", **mine, case="INV-9", result="corrected")
    check("one correction starts the count again", (await job())["freedom"]["unchanged_in_a_row"] == 0)


async def _score(app: _App, now: datetime, save: Path | None) -> list[dict[str, Any]]:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    results: list[dict[str, Any]] = []
    correction = "Check the purchase order number before posting."

    def check(name: str, passed: Any, seen: Any = None) -> None:
        results.append({"check": name, "passed": bool(passed), "seen": seen})

    server = StdioServerParameters(command=sys.executable, env=app.env,
                                   args=[str(ROOT / "mcp_server" / "launcher.py"), "--client", "claude_code"])
    with open(app.folder / "mcp.log", "w", encoding="utf-8") as log:
        async with stdio_client(server, errlog=log) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            agent = _Agent(session, save)
            await _connect(agent, app, check)
            truth = _load(app, now)  # work recorded since, over the weeks after that answer
            await _first_day(agent, truth, check)
            await _work_history(agent, truth, check)
            await _process_analyses(agent, app, check)
            await _teach(agent, correction, check)
            await _earn_freedom(app, agent, check)
        # A new conversation, as another day or another AI app would have it.
        async with stdio_client(server, errlog=log) as (read, write), ClientSession(read, write) as session:
            await session.initialize()
            await _taught(_Agent(session, None), correction, check)
    return results


def run(save: Path | None = None) -> list[dict[str, Any]]:
    now = datetime.now(timezone.utc)
    if save is not None:
        save.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="owg-agent-answers-", ignore_cleanup_errors=True) as folder:
        with _App(Path(folder), now) as app:
            return asyncio.run(_score(app, now, save))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--save", type=Path, help="also write every answer to this folder")
    results = run(parser.parse_args().save)
    for item in results:
        print(("pass  " if item["passed"] else "FAIL  ") + item["check"]
              + ("" if item["passed"] else f"\n      seen: {str(item['seen'])[:500]}"))
    failed = sum(not item["passed"] for item in results)
    print(f"{len(results) - failed} of {len(results)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
