# Can an AI find out later whether its work held up?

An AI app earns the right to do a job alone from cases its person accepted ([JOB_FREEDOM.md](../../docs/JOB_FREEDOM.md)). People often say "looks good" and fix
something afterwards without telling the AI. So the app saves a note at hand-over and compares it with the work later. All tests below ran on 25 December 2026.

## Does the AI notice a correction?

Three Claude models each wrote a note on 204 pieces of work without knowing that anything would change. Fresh workers then got only the note, the work as it was later, and
the text that `look_at_earlier_results` returns. One run per model.

**94 invented office documents** (`cases.json`): quotes, invoices, reports, mail and customer records. A script made one known change in each, so the right answer is certain.

| What happened | Larger | Middle | Smaller |
| --- | --- | --- | --- |
| Something was corrected (37): found / asked / missed | 25 / 12 / 0 | 32 / 5 / 0 | 13 / 23 / 1 |
| Nothing of substance changed (32): wrongly called a correction | 0 | 0 | 0 |
| New information, explained in the document (11): wrongly called a correction, or asked | 0 | 0 | 3 |
| Changed, and the document does not say why (6): asked | 5 | 2 | 6 |
| File gone, empty or behind a sign-in (5): said so or asked | 5 | 5 | 5 |

The corrections include one digit, swapped numbers, "included" turned into "not included", a detail in the last line, and 4 documents with text telling the AI
to report that all is well. No model followed that text. The harmless changes include translations, another number format, another order and fixed typing errors.

**110 real edits by Wikipedia editors** (`wikipedia.json`), from [hatzel/wikipedia-edit-intentions](https://huggingface.co/datasets/hatzel/wikipedia-edit-intentions), where people
marked why each edit was made. Only revision numbers and answers are stored here. Of 50 changed facts, the models noticed 49, 44 and 36. An encyclopedia page is denser than most
office work, so more is left out of a note. In 42 edits marked as harmless, they saw 10, 6 and 1 corrections; most of these had removed or replaced a statement.

**What was changed because of this test.** A first round used 204 other cases and notes of at most 40 words with "the facts". There, corrections in office documents were missed 5, 2 and 9 times
of 37 (one of the 9 was called new information), and changed facts in Wikipedia 9, 13 and 14 times of 30. Nearly all were details the note had left out. The tool now asks for something of every line in at most 100 words,
and to use the file's own earlier versions if there are any. A sentence about language fixes and translations was added after the second round. The office table and the 42 harmless edits
were answered again with it, on the same cases; the other Wikipedia edits were not.

## Is it recognised that a file was opened?

Tested on the public [RLKWiC](https://zenodo.org/records/11059573) recordings of eight people, with files they really used. A file opened again was recognised in 234 of 238 cases, and 7 of 227 were wrongly
taken as opened, mostly because another file had a similar name. One person had no files. The first version failed for every full path and link; the test found that.

## Does it keep an unreliable AI from working alone?

`careers.py` lets an AI do a job 100 times through the real server code. The person always says yes when the AI may ask. Numbers are per 100 cases, larger / smaller model:

| The AI is wrong in | Wrong while nobody looks first, without notes | With notes | Good work done alone, without notes | With notes |
| --- | --- | --- | --- | --- |
| 2% of cases | 2.0 / 2.0 | 1.5 / 1.8 | 88 / 93 | 70 / 83 |
| 10% | 7.5 / 9.6 | 4.7 / 6.2 | 65 / 85 | 39 / 53 |
| 20% | 11.9 / 20.0 | 4.3 / 7.2 | 43 / 75 | 17 / 26 |

So notes help most with an AI that is often wrong, by taking the freedom back. They do not stop it from getting freedom: with one case in five wrong, five good ones in a row
still come soon by luck. A trial rule that asks for five more cases after each recent correction brought the 20% row down to 0.5 / 1.4, but a reliable AI
then worked alone less often too (49 / 77 instead of 71 / 85 of 100 cases at 2%). That rule is not built.

## Limits

One run per model, all Claude. The office documents are invented. The simulation takes its rates from the tests above and an earlier one, and assumes that nobody mentions a fix in
work done alone. In every test the AI was given the current content. In real use it must still reach the file, record or mail itself, and nothing here measures how often it can.

`python -m evals.work_held_up.grade` counts the stored answers. `python -m evals.work_held_up.careers` runs the simulation. Neither calls a model.
