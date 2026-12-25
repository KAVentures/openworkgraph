# Can an AI find out later whether its work held up?

An AI app earns the right to do a job alone from cases its person accepted (see [JOB_FREEDOM.md](../../docs/JOB_FREEDOM.md)). People often say "looks good" and fix
something afterwards without telling the AI. This test asks whether the AI can find that out by comparing its own note with the work as it is later.

**The cases.** 40 invented pieces of office work: quotes, invoices, reports, customer notes and mail. There are 5 for each of 8 situations. `cases.json` holds what was
handed over, the note, the work two days later, and the answers.

**The test.** A larger and a smaller Claude model each read all 40 with the text that `look_at_earlier_results` returns, once each, on 25 December 2026.
The answers were compared with the situation each case was written for.

| What really happened | Larger model | Smaller model |
| --- | --- | --- |
| Corrected without telling the AI (15) | 9 found, 3 asked, 3 missed | 4 found, 8 asked, 3 missed |
| Corrected and said so (5) | 5 found | 1 found, 4 asked |
| Only new information added (5) | 3 right, 2 asked | 2 right, 3 asked |
| Accepted, nothing changed (5) | 5 right | 5 right |
| Never opened (10) | 10 "held up" | 10 "held up" |
| Questions in 40 cases | 5 | 15 |

**What was learned**

- No good work was mistaken for a correction. With earlier wording that did not say "if you cannot tell, ask", 2 of 5 additions of new information were.
- "Held up" is a fair answer for work nobody opened, but it says nothing about acceptance. So OpenWorkGraph does not count such a case unless the person said
  in the chat that they had accepted it.
- The recording of windows, clicks and key counts could not replace the look. In an earlier run on the same cases it caught 0 of 5 and 1 of 10 wrongly
  accepted cases.
- Three corrections were missed by both. One was made in a colleague's own copy. The others looked like new information.

**Limits.** The cases are invented and few, and the AI was given the current content of each one. In real use it must still be able to open the file, record or mail itself.

Run `python -m evals.work_held_up.grade` to count the stored answers again.
