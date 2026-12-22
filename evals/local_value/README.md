# Does a local model answer better with OWG? A small synthetic check

This runs one local model on 24 questions about a made-up fortnight of office
work, once in each of three arms: without OWG, with OWG's raw trace, and with OWG's goal
search plus the trace. It needs no account, API key or paid service.

It is **not** evidence of real-world value. The person, files and events are
invented, the questions were written by the people who build OWG, and one small
model is tested. The study that could show product value is described in
[`../README.md`](../README.md) and needs real, independently checked episodes.

## What is real and what is simulated

- **Real:** the OWG server, its MCP server and tools, saved-history permission,
  redaction, and the model.
- **Simulated:** the observed events (`world.py`) and a shared drive with
  `search_files` and `read_file`. Every arm has the drive, including who last
  changed each file and when, so the arm without OWG has a fair chance.

| Questions | Count | What settles them |
| --- | --- | --- |
| history | 12 | only what the person or their AI agent did |
| source | 6 | a file on the drive; OWG should not be needed |
| unknown | 6 | nothing; the right answer is to say so |

The arms get the same instructions, and OWG is not mentioned in them. Tool
descriptions are the ones OWG ships. The order of the runs is shuffled.

## Grading

`grade.py` compares the answer with a fixed key; no model grades anything.
`tests/test_local_value_benchmark.py` works out every history answer from the
events again, so the key cannot drift from the data. An answer that names two
files is wrong. Saying `INSUFFICIENT` when an answer existed counts as
"abstained", which is not correct but is kept apart from a wrong claim. A
citation counts as returned by a tool only if its text appeared in a tool
result in that same run.

## Two question sets

- `--set first` (`world.py`, committed in `73220897d` before any model run) became
  **development data**. A run on it was stopped after 16 of 72 answers. Those
  answers were read and OWG was changed because of them, so its results show
  nothing about the improved OWG.
- `--set holdout` (`holdout.py`, committed in `09cdcc228`) has another person,
  other files and 24 other questions. It is the set to compare versions on.

What to know about the second set before trusting it:

- The people who improved OWG also wrote its questions. No answer to them was
  read before the improved version was frozen, but the questions were known.
- A first run on it was stopped after two questions, without reading the
  answers, because the made-up history did not look like the recorder's output.
  `b69132005` rebuilt the history of both sets: a row at least every two
  minutes, plus one per click and scroll.
- OWG was still being changed while the baseline ran.

## Limits

- One run per question and arm, so a difference of a few questions can be chance.
- The arm without OWG does not depend on the OWG version, so it runs once and is
  reused in the comparison.
- The grader accepts fixed wording only. A correct "I cannot tell" that leaves
  out the word `INSUFFICIENT` is graded wrong. This was seen on the first set,
  and the grader was left as it was.
- Times are approximate. The model runs on a shared CPU, and other work ran on
  the same machine during the baseline.

## Results: is the right file in the reply?

`retrieval.py` asks OWG directly, without a model, and checks whether the right
file is in the first 14,000 characters of one reply. "Before" is main at
`058ac1a9d`, "after" is `b82ca6a95`. Measured 2026-12-22; details are in
`results/`.

| Call, on questions about past work | Second set, before | after | First set, before | after |
| --- | --- | --- | --- | --- |
| Trace for the named day or week, plain dates | 0 of 11 | 11 of 11 | 0 of 10 | 10 of 10 |
| The same with exact times | 4 of 11 | 11 of 11 | 3 of 10 | 10 of 10 |
| Goal search with the question itself | 2 of 12 | 4 of 12 | 1 of 12 | 5 of 12 |

This is a low bar. Other files are in the reply too, so a model can still pick
the wrong one, and it must ask for the right day first. **Goal search is still
weak on questions about a time**, because it matches words. After these numbers
were seen, it was given `named_period`, which tells the AI app which dates to
ask for. The first set was also used while improving OWG.

    python -m evals.local_value.retrieval --set holdout
    python -m evals.local_value.retrieval --set holdout --owg-root OTHER_CHECKOUT

## Results: does a model answer better?

Not finished yet.

## Run it

Start any OpenAI-compatible model server on `127.0.0.1`, then:

    python -m evals.local_value.run --out DIR --model-url http://127.0.0.1:8099/v1 --model NAME
    python -m evals.local_value.grade DIR

To compare two OWG versions on the second set, give each its own checkout and
folder. `--resume` continues a run that was interrupted.

    python -m evals.local_value.run --set holdout --owg-root OLD --out OLD_DIR --model-url URL --model NAME
    python -m evals.local_value.run --set holdout --owg-root NEW --arms raw,goal --out NEW_DIR --model-url URL --model NAME
    python -m evals.local_value.grade OLD_DIR new=NEW_DIR

The runner refuses model addresses other than `127.0.0.1`. OWG runs in a
temporary folder and never touches an existing installation.
