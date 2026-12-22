"""Are jobs found when they happen inside a busy day, with no pause around them?

    python -m evals.repeated_passages

Ten synthetic days per seed, written the way the desktop recorder writes them.
Between planted jobs the person uses random apps. ``random`` has no jobs, so
everything reported there is false. Synthetic, and apps are chosen evenly;
real days have habits that are not jobs, so expect more false finds in real use.
"""
from __future__ import annotations

import json
import random
from datetime import UTC, datetime, timedelta
from typing import Any

from server.procedural_feedback import _safe_desktop_surface
from server.repeated_passages import repeated_passages

from .repeated_workflow_discovery import APPS, WORKFLOWS, _as_recorded

FEW_APPS = ["Outlook", "Excel", "Word", "Chrome", "Teams", "Fortnox"]
FEW_JOBS = {"invoice": ["Outlook", "Excel", "Fortnox", "Outlook"], "report": ["Teams", "Excel", "Word"]}
SCENARIOS: dict[str, dict[str, Any]] = {
    "same_every_time": {},
    "three_in_ten_done_differently": {"variant_share": 0.3},
    "done_on_half_the_days": {"day_share": 0.5},
    "six_apps_only": {"apps": FEW_APPS, "jobs": FEW_JOBS},
    "random": {"day_share": 0.0},
    "random_long_days": {"day_share": 0.0, "blocks": 8},
    "random_six_apps_only": {"apps": FEW_APPS, "jobs": FEW_JOBS, "day_share": 0.0},
}


def day_events(seed: int, *, apps: list[str] = APPS, jobs: dict[str, list[str]] = WORKFLOWS,
               variant_share: float = 0.0, day_share: float = 1.0, blocks: int = 1) -> list[dict[str, Any]]:
    rnd, events = random.Random(seed), []
    for day in range(10):
        at = datetime(2026, 11, 2, 8, tzinfo=UTC) + timedelta(days=day)
        for name in rnd.sample(list(jobs), len(jobs)) * blocks:
            path = [rnd.choice(apps) for _ in range(rnd.randint(4, 9))]
            job = list(jobs[name])
            if rnd.random() < variant_share:
                if rnd.random() < 0.5:
                    job.insert(rnd.randrange(1, len(job)), rnd.choice(apps))
                else:
                    job.pop(rnd.randrange(len(job)))
            for app in path + (job if rnd.random() < day_share else []):
                seconds = rnd.randint(6, 40)
                events.append({"event_id": f"e{len(events)}", "observed_at": at.isoformat(), "session_id": f"day-{day}",
                               "app": app, "window_title": f"{app} window", "event_type": "focus_span",
                               "source": "desktop", "device_id": "device", "duration_seconds": seconds, "metadata": {}})
                at += timedelta(seconds=seconds)
    return _as_recorded(events, seed)


def run(seeds: range = range(1, 21)) -> dict[str, Any]:
    out = {}
    for name, spec in SCENARIOS.items():
        jobs = {tuple(map(_safe_desktop_surface, steps)) for steps in spec.get("jobs", WORKFLOWS).values()}
        planted = spec.get("day_share", 1.0) > 0
        found = false = 0
        for seed in seeds:
            steps = [tuple(row["steps"]) for row in repeated_passages(day_events(seed, **spec))]
            found += len(jobs & set(steps)) if planted else 0
            false += sum(row not in jobs for row in steps) if planted else len(steps)
        out[name] = {"jobs_found_exactly": f"{found} of {len(jobs) * len(seeds) if planted else 0}",
                     "other_sequences_reported_per_history": round(false / len(seeds), 2)}
    return out


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
