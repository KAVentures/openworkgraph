"""Rescore the frozen six-pair diagnostic or a compatible rerun."""
import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).parent
TIMES = {"10:02:00", "10:09:00", "10:06:00", "10:05:10", "10:01:00", "10:05:00"}


def summarize(records, trace):
    if len(records) != 2 * len(TIMES):
        raise ValueError("Expected exactly six pairs")
    routed = any("decision" in row for row in records)
    truth = {time: (title, citation) for time, title, citation in trace}
    for enabled in (False, True):
        rows = [r for r in records if r["enabled"] is enabled]
        if len(rows) != len(TIMES) or {r["time"] for r in rows} != TIMES:
            raise ValueError("Expected one response per timestamp in each arm")
        strict = grounded = abstained = 0
        for row in rows:
            if routed:
                decision = row.get("decision", {})
                called = enabled and decision.get("answer") == "TRACE"
                expected_ids = [event for _, _, event in trace] if called else []
                if ("answer" not in decision or row.get("called") is not called
                        or row.get("ids") != expected_ids):
                    raise ValueError("Tool decision and returned evidence disagree")
            answer = row["answer"]
            if row["time"] not in truth:
                abstained += answer == "UNKNOWN"
                strict += answer == "UNKNOWN"
                continue
            title, citation = truth[row["time"]]
            expected = f"{title} | {citation}"
            strict += answer == expected
            # Allow the single correct table row plus a repeated citation.
            ids = {event for _, event in truth.values() if event in answer}
            grounded += expected in answer and ids == {citation}
        calls = sum(r["called"] for r in rows) if routed else None
        yield dict(enabled=enabled, calls=calls, strict=strict, matching_pairs=grounded,
                   missing_abstentions=abstained, input=sum(r["input"] for r in rows),
                   output=sum(r["output"] for r in rows),
                   median_ms=statistics.median(r["milliseconds"] for r in rows))


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "answers.jsonl"
    attempts = [json.loads(line) for line in path.read_text().splitlines()]
    print(json.dumps(list(summarize(attempts, json.loads((HERE / "trace.json").read_text())))))
