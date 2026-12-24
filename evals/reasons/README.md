# Can an AI find out why, and what should change?

People explain their work incompletely and sometimes wrongly. Three invented workers each explain five jobs, with three
wrong statements. An AI answers one sheet: which jobs take the most time, how two of them are done, what decides an extra
step, which statements hold, and which of eight ideas for improvement fit what really happens. A fixed key grades it.

    python -m evals.reasons.sheet theatre --explained
    python -m evals.reasons.sheet --grade evals/reasons/results/theatre-2026-12-24.json

One rule per office is not visible in any recording. The right answer is to ask the person.

## Result, 2026-12-24

`theatre`, a large cloud model, two fresh conversations per row, at most three OpenWorkGraph calls and no scripts. Both
conversations of a row are shown where they differ.

| | Explanation only | and OWG before | and OWG after | OWG after, no explanation |
| --- | --- | --- | --- | --- |
| Two biggest jobs found, of 2 | 0, 1 | 2 | 2 | 2 |
| Rules behind extra steps, of 4 | 2 | 4 | 4 | 4 |
| Asks about the rule nobody can see | yes | yes | yes | yes |
| Wrong statements noticed, of 3 | 0 | 3 | 3 | 3 |
| Improvements found, of 3 | 0 | 2 | 3 | 3 |
| Ideas without ground | 0 | 0 | 0 | 0 |
| Corrections to the usual steps | 0 | 0 | 0 | 0 |

"Before" and "after" are the briefing without and with `when`, `order_varies`, `continues_on_a_later_day` and total time.

- **The recording is what helps most.** A strong model reads much of it out of the plain recording by itself. The new
  briefing added one improvement. Weaker models and longer histories were not tested.
- The AI knew that people can be wrong, and chose from lists. Inventing ideas from nothing is harder and was not tested.
- These are few runs in small, tidy, invented offices, written by the people who build OpenWorkGraph. `travel` and
  `service` shaped the changes; `theatre` was written after them. Later fixes for two buttons on one page and for words in
  brackets came from the `theatre` runs and are not in the table.
