"""An AI does one job 100 times through the real server code. How many cases does it get wrong while nobody looks first?

The person says yes whenever the AI may ask. How often the look finds a silent correction is taken from the README's results.
"""
from __future__ import annotations

import random
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from server import db, job_freedom, job_notes
from shared.workflow_knowledge import KnowledgeWrite

JOB_CASES = 100
MODELS = {  # how often it calls a case accepted that is corrected later; what the look says of such a case, and of a good one
    "larger": (0.5, {"corrected": .67, "ask": .17, "added": .15, "held_up": .01}, {"held_up": .93, "added": .04, "corrected": .03}),
    "smaller": (1.0, {"corrected": .25, "ask": .50, "added": .07, "held_up": .18}, {"held_up": .95, "added": .04, "ask": .01})}


def career(model: str, wrong: float, notes: bool, jobs: int = 20, seed: int = 7) -> dict[str, float]:
    said_fine, on_wrong, on_right = MODELS[model]
    chance, now = random.Random(seed), [datetime(2027, 1, 1, tzinfo=timezone.utc)]
    kept = db.DB_PATH, job_notes._now, job_freedom._today, job_notes.opened_since
    count = {"alone": 0, "wrong_alone": 0, "questions": 0}

    def report(job: str, case: str, result: str, **more: str) -> dict:
        return job_freedom.record_result(job_freedom.JobResult(workflow_id=job, client="app", case=case, result=result, **more))

    with tempfile.TemporaryDirectory() as folder:
        try:
            db.DB_PATH = Path(folder) / "work.db"
            job_notes._now, job_notes.opened_since = lambda: now[0], lambda _note: True
            job_freedom._today = lambda: now[0].date().isoformat()
            job_freedom.keep_notes(notes)
            for number in range(jobs):
                job, truth, alone = f"job-{number}", {}, False
                job_freedom.knowledge.save("local", KnowledgeWrite(workflow_id=job, title="Job", procedure="1. Do it", source_client="test",
                                                                   expected_revision=0, user_confirmed=True))
                for index in range(JOB_CASES):
                    now[0] += timedelta(days=1)
                    for note in job_freedom.to_look_at(job, "app")["cases"]:
                        is_wrong = truth[note["case"]]
                        options = on_wrong if is_wrong else on_right
                        result = chance.choices(list(options), list(options.values()))[0]
                        if result == "ask":
                            count["questions"] += 1
                            result = "corrected" if is_wrong else "held_up"
                        alone = report(job, note["case"], result)["level"] == "alone"
                    case, is_wrong = f"case {index}", chance.random() < wrong
                    truth[case] = is_wrong
                    count["alone"] += alone
                    count["wrong_alone"] += alone and is_wrong
                    heard = is_wrong and chance.random() >= said_fine
                    state = report(job, case, "corrected" if heard else "not_reviewed" if alone else "unchanged", delivered="x", where="work")
                    if state.get("may_ask_to_do_it_alone"):
                        state = job_freedom.change(job_freedom.FreedomChange(workflow_id=job, client="app", may_do_alone=True, user_confirmed=True))
                    alone = state["level"] == "alone"
        finally:
            db.DB_PATH, job_notes._now, job_freedom._today, job_notes.opened_since = kept
    return {key: round(value / jobs / JOB_CASES * 100, 1) for key, value in count.items()}


if __name__ == "__main__":
    for model in MODELS:
        for wrong in (.02, .05, .1, .2, .33):
            for notes in (False, True):
                print(model, f"wrong {wrong:.0%}", "with notes" if notes else "without  ", career(model, wrong, notes), flush=True)
