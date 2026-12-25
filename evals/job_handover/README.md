# Can an AI take over a job without being told how?

An AI gets a job, such as "a supplier invoice came in, please handle it", and must plan it the way the worker does it.
One local model runs every job in a fresh conversation, with the same instructions, in three arms:

| Arm | What it has |
| --- | --- |
| `control` | the shared drive, which holds a few guides; one of them is outdated |
| `owg` | the drive and OpenWorkGraph: goal search, first-day briefing and trace |
| `told` | the drive and the worker's own explanation: the best to expect from this model |

A third workplace, `wholesale`, asks another question: does OpenWorkGraph catch what a person forgets to explain? See
[below](#what-people-forget-to-explain). It has three more arms:

| Arm | What it has |
| --- | --- |
| `partly` | the drive and the explanation with things left out |
| `partly_owg` | that and OpenWorkGraph |
| `partly_log` | that and the whole recording as plain text, for the AI to interpret by itself |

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
  last window of a job, so a job of 71 minutes was given as 61. That is fixed, and `property`, `school`, `museum` and `workshop` now come out in the right order. At `wholesale`
  the job with a long phone call in it is still given as 23 minutes instead of 64.
- It never picked a job that this person does not do.
- Two invented workplaces and one run each. `museum` had been used to improve OpenWorkGraph before.

## What people forget to explain

`wholesale` was committed before any model ran on it. The worker leaves out two routine checks, two exceptions that follow
a rule about the amount, and a phone call that no recording shows. One explanation leaves nothing out. All arms are told
that people leave things out. Ten jobs, one run each, 2026-12-24.

**Qwen3-8B (4-bit), looking things up itself, one job at a time**

| | `partly` | `partly_log` | `partly_owg` before | `partly_owg` after |
| --- | --- | --- | --- | --- |
| Forgotten steps caught, of the 8 that were recorded | 0 | 2 | 0 | **3** |
| Whole plan right | 2 | 0 | 1 | **3** |
| Corrections | 29 | 36 | 24 | **14** |
| Explained steps lost, of 38 | 9 | 13 | 10 | **6** |
| Needless questions | **0** | **0** | **0** | 1 |

**A large cloud model, given everything at once, five jobs per conversation**

| | `partly` | and the recording | and the drafts | and both |
| --- | --- | --- | --- | --- |
| Forgotten steps caught, of the 8 that were recorded | 4 | **8** | **8** | **8** |
| Whole plan right | 4 | **8** | **8** | **8** |
| Corrections | 6 | 4 | **2** | 4 |
| Needless questions | **0** | **0** | **0** | **0** |

- "Before" had no draft for the two most frequent jobs. The drafts were fixed on this same workplace, so "after" is
  flattered. No other workplace has tested that fix with a model.
- Only one comparison is unlikely to be chance: the small model needed fewer corrections with OpenWorkGraph than with the
  plain recording (7 jobs against 0, p = 0.016, not corrected for the number of comparisons). OpenWorkGraph against the
  explanation alone is 5 against 1 (p = 0.22) and, for the large model, 4 against 0 (p = 0.125).
- The large model read the recording as well as the drafts. That is why `get_workflow_trace` now has `detail="plain"`. No
  model has been tested with that tool itself yet, only with the same kind of text in the prompt.
- The list of places names "Request release" and "Ask for approval", so an AI can guess the exceptions. The large model did,
  which is why it caught 4 without any recording. The two routine checks it caught only with OpenWorkGraph.
- The small model twice left out a check that the draft did list. The briefing now says that a step the person did not
  mention must not be dropped. That change has not been measured.
- We chose what the worker forgets. Whether real people forget such things needs real people.

The answers are in `results/wholesale-*`. The runs without any explanation are not included.

## Run it

    python -m evals.job_handover.run --drafts                      # no model: what OpenWorkGraph says about each job
    python -m evals.job_handover.run --office school --out DIR --model-url http://127.0.0.1:8099/v1 --model NAME
    python -m evals.job_handover.grade DIR [LABEL=DIR ...]

`--owg-root` tests the OpenWorkGraph of another checkout.

For agents that bring their own model, `python -m evals.job_handover.desk` hands out one ticket for each job and arm. Start a fresh agent
for each ticket and let it use only that ticket. The agent does not see its arm or the key. `--where` asks the questions about where to use AI instead.
