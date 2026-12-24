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
- `--set fresh` and `--set fourth` are a third and fourth set, described with their results below.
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

**Somewhat, but this check is too small to prove it.** Second question set, 24 questions, one run each,
Qwen3-8B (4-bit) on a CPU, finished 2026-12-23. "Before" is main at `058ac1a9d`, "after" is `b82ca6a95`.

| Correct answers | Without OWG | Trace, before | Trace, after | Goal search and trace, before | after |
| --- | --- | --- | --- | --- | --- |
| history (12) | 2 | 3 | 5 | 4 | **6** |
| source (6) | 5 | 4 | 3 | 4 | **6** |
| unknown (6) | 2 | 3 | 3 | **4** | 2 |
| All (24) | 9 | 10 | 11 | 12 | **14** |
| Wrong claims | **4** | 7 | 7 | 5 | 6 |
| Said it could not tell, though an answer existed | 8 | 7 | 6 | 7 | **4** |
| No answer | 3 | 0 | 0 | 0 | 0 |
| Median seconds | **43** | 51 | 78 | 71 | 112 |

- No difference here is statistically reliable. The largest, 14 against 9, has p = 0.23 (exact McNemar test).
- OWG found more answers about past work, but half of those questions still went unanswered or wrong.
- **OWG also led to more wrong claims than having no OWG.** With more titles to look at, the model twice tied
  unrelated work to something that never happened: an invitation given as the file prepared for a meeting, and
  a fee proposal guessed for an unknown tender.
- Answers with OWG took longer. The first of the "after" runs shared the CPU with other tests, so the
  before and after times cannot be compared.

**Wording.** Most "unknown" answers graded wrong do say that nothing was found, without the required word
`INSUFFICIENT`. Counting those as right gives 11 without OWG, 13 and 14 with the trace, and 14 and 16 with goal
search. We read them ourselves, knowing which arm each came from, so this is a side note, not the result.

**What went wrong most.** With goal search, in three of the twelve history questions the model turned "Monday",
"Tuesday" or "Wednesday" into the wrong date, found nothing and gave up. OWG has since been changed to accept such
words as dates. That is not part of these results, and this set can no longer test it fairly, because its answers
have been read.

The answers, settings and grades are in `results/answers-holdout-*`.

## Third set: did the day timeline help?

**No, not by itself.** Another person and 28 other questions, more of them about days and order, one run each, same
model, finished 2026-12-23. "Before" is `120ec93f3`; "after" is `485146d06`, the first version with `day_timeline`.

| Correct answers | Without OWG | Goal search and trace, before | after |
| --- | --- | --- | --- |
| history (14) | 2 | 6 | **7** |
| source (6) | **4** | 3 | 2 |
| unknown (8) | **3** | 2 | 2 |
| All (28) | 9 | **11** | **11** |
| Wrong claims | **9** | 14 | 11 |
| Said it could not tell, though an answer existed | 6 | **3** | 6 |
| No answer | 4 | 0 | 0 |
| Median prompt tokens | **1,391** | 10,571 | 5,044 |

- No difference in correct answers is statistically reliable (after against no OWG: p = 0.75).
- The replies cost the model half as many tokens as before, with the same number of right answers.
- **Questions about what a document says went worse with OWG than without.** The model asked OWG, which knows titles
  and times, found nothing and did not open the file.
- Times are not compared: other work shared the CPU.
- By our own reading, which is not blind, counting answers that say in other words that nothing was found gives 10
  without OWG, 15 before and 14 after.
- Before the change was made, a check without a model had shown that goal search found the right file for 3 of the 14
  history questions here. The change itself was designed on the second set.
- 14 of the "after" answers ran with a context window of 24,576 tokens and all others with 20,480. Every question
  fit in both.

**What went wrong most.** The model often sent a guessed moment, such as "now", as the dates, found nothing and gave
up. A day sent as dates did not get its timeline. OWG has since been changed for both, and its tools now say that they
do not know what a document says. This set can no longer test those changes, because its answers led to them. The
fourth set (`fourth.py`) was written for that before anything was run on it.

The answers, settings and grades are in `results/answers-fresh-*`.

## Fourth set: do the later fixes help?

**No reliable difference in correct answers; the replies cost about half as much.** Another person and 24 new
questions, written before anything was run on them, one run each, same model, finished 2026-12-24. "Before" is
`120ec93f3`; "after" is `6db676354`, with the timeline for a day sent as dates and for a guessed moment. There was no
run without OWG.

| Correct answers | Goal search and trace, before | after |
| --- | --- | --- |
| history (14) | 4 | **5** |
| source (4) | 2 | 2 |
| unknown (6) | 2 | **3** |
| All (24) | 8 | **10** |
| Wrong claims | 13 | 13 |
| Said it could not tell, though an answer existed | 3 | **1** |
| Failed tool calls | 4 | **0** |
| Median prompt tokens | 9,690 | **5,228** |

- 10 against 8 can easily be chance (p = 0.75). By our own reading, which is not blind, both answer 11 acceptably.
- About half the questions are of the kind that was changed, so this set favours the "after" version if anything.
- **In 5 of the 9 history questions that failed, the reply did contain the answer** (n05 to n09), checked by making the
  same calls again. This small model misread it. Whether a stronger model reads it better has not been measured.
- Two causes were in OWG and have been changed since. A reply could show a whole day and also say `no_relevant_match`
  (n05, n06). And a file from today that shares one word with the question hid an older meeting that shares them all
  (n04). Those changes came from these answers, so this set can no longer test them.

The answers, settings and grades are in `results/answers-fourth-*`.

### Both sets again, after those changes

**No improvement: 21 of 52 correct before, 21 of 52 after.** `f364f32bf`, same model, one run each, 2026-12-24. The
changes came from these answers, so this can show that something broke, not that OWG helps on new questions.

| | Third set (28), earlier | again | Fourth set (24), earlier | again |
| --- | --- | --- | --- | --- |
| Correct answers | 11 | **14** | **10** | 7 |
| Wrong claims | 11 | 12 | 13 | 14 |
| Failed tool calls | 4 | 8 | 0 | 1 |
| Median prompt tokens | 5,044 | 7,194 | 5,228 | 5,587 |

- "Earlier" is `485146d06` for the third set and `6db676354` for the fourth. Neither difference is reliable (p = 0.375
  for each).
- Some "wrong claims" are honest replies such as "not recorded in the current work history" (w02, w06). Only the exact
  word INSUFFICIENT counts. The rule was fixed before the runs and has not been changed.
- One cause was in OWG. Asked about "this morning" (n11), the model asked for 9 December, the example date in our own
  tool description. The examples are now relative days. That change has not been measured.
- All 8 failed calls in the third set sent a title or a phrase as a date. The error says what to do instead, but this
  model often repeated the call.

The answers, settings and grades are in `results/answers-fourth-rerun*` and `results/answers-fresh-rerun*`.

**The date.** The connector works out "yesterday" from the computer's date, but the questions are asked on 18 December
2026. For the results of the third and fourth sets that date was set by hand in each version under test. `connector.py`
now does it, so the benchmark gives the same dates on any day.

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
