# Can an AI take over a job without being told how?

An AI gets a job, such as "a supplier invoice came in, please handle it", and must plan it the way the worker does it.
One local model runs every job in a fresh conversation, with the same instructions, in three arms:

| Arm | What it has |
| --- | --- |
| `control` | the shared drive, which holds a few guides; one of them is outdated |
| `owg` | the drive and OpenWorkGraph: goal search, first-day briefing and trace |
| `told` | the drive and the worker's own explanation: the best to expect from this model |

It needs no account, API key or paid service. **The workplaces are invented** by the people who build OpenWorkGraph, so
this shows whether the idea works and what to fix. It is not evidence of value for real companies.

## The jobs

Each workplace has four weeks of recorded work with interruptions, and 15 jobs to hand over:

- **recorded** (10): five recurring jobs, each asked for once in words close to its windows and once in other words.
  In three of them some cases need an extra step.
- **seldom** (1): done twice, too rarely for a drafted procedure.
- **documented** (1): never recorded, but a current guide describes it.
- **unknown** (3): never done and written nowhere. The right answer is no steps.

`property` came first; OpenWorkGraph was changed because of what it showed. `school` was written and committed before
those changes and not looked at while making them. Trust `school` more for whether the changes help.

`museum` and `workshop` came later in the same way. `museum` led to the "ask first" instructions; `workshop` was written
after that code was frozen.

## Results on an unseen workplace

`workshop`, a bicycle shop: 10 recorded jobs with 38 steps, one run on 24 December 2026. The files are in `results/`.

| Model | Arm | Whole plan right | Steps right | Wrong steps |
| --- | --- | --- | --- | --- |
| Small local model (Qwen3 8B), no reasoning | `control` | 0 | 13 | 54 |
| | `owg` | 0 | 20 | 141 |
| | `told` | 4 | 30 | 5 |
| Frontier model (Claude) | `control` | 0 | 0 | 0 |
| | `owg` | **10** | **38** | **0** |
| | `told` | 10 | 38 | 0 |

- **The small model failed.** It got the right description and used it badly. Do not hand work over to such a model.
- **The frontier model** took over every job as well as when the worker explained it. In all six jobs with a step that only some
  cases need, it said it would ask. It invented nothing for the three jobs this person never does.
- Without OpenWorkGraph the frontier model found nothing out and gave no steps, as it was told to in that case.
- The frontier run was made after the small model had failed, with the same OpenWorkGraph. It is one run on one invented workplace,
  and it grades plans, not finished work.

## Grading

The AI picks its steps from one numbered list of about 30 places, so a fixed key grades it and no AI judges.

- **Corrections:** every step the worker has to add or take out. A step in the wrong place counts twice.
- **Whole plan right:** the same places in the same order, nothing extra.
- **Asked about the exception:** the step that only some cases need is under "ask". Doing it every time is an error.

A plan is not the work itself: nothing is clicked, and judgement within a step is not tested.

## Where should AI be used?

`where.py` asks four questions about the same workplaces: which jobs take the most time, which is done most often, which
always go the same way, and which this person never does. The model chooses from 11 jobs that all sound normal for the
place; the person does 6 of them. The key is counted from the recorded work. There is no `told` arm.

    python -m evals.job_handover.where --out DIR --model-url http://127.0.0.1:8099/v1 --model NAME
    python -m evals.job_handover.where --grade DIR

One run on 25 December 2026 with a frontier model (Claude), a fresh agent for each question, at `workshop` and `museum`:

| Arm | Completely right | Did not know | Wrong |
| --- | --- | --- | --- |
| `control` | 0 of 8 | 8 | 0 |
| `owg` | **7 of 8** | 0 | 1 |

- The wrong answer named the right three jobs with the second and third swapped. OpenWorkGraph caused that: it did not count the time in the
  last window of a job, so a job of 71 minutes was given as 61. That is fixed, and all four workplaces now come out in the right order.
- It never picked a job that this person does not do.
- Two invented workplaces and one run each. `museum` had been used to improve OpenWorkGraph before.

## Run it

    python -m evals.job_handover.run --drafts                      # no model: what OpenWorkGraph says about each job
    python -m evals.job_handover.run --office school --out DIR --model-url http://127.0.0.1:8099/v1 --model NAME
    python -m evals.job_handover.grade DIR [LABEL=DIR ...]

`--owg-root` tests the OpenWorkGraph of another checkout.

For agents that bring their own model, `python -m evals.job_handover.desk` hands out one ticket for each job and arm. Start a fresh agent
for each ticket and let it use only that ticket. The agent does not see its arm or the key. `--where` asks the questions about where to use AI instead.
