# Real recordings

The other benchmarks invent an office, and an invented office is tidier than real work. This one loads a public recording of
eight real knowledge workers into a temporary OpenWorkGraph and looks at what comes out. The first part uses no AI model.

**Data:** [RLKWiC](https://zenodo.org/records/11059573), Bakhshizadeh, Jilek, Schröder, Maus and Dengel (DFKI), CC BY 4.0:
window titles, web pages and copies over two months, with the project each person said they were on. OpenWorkGraph never sees
the project. The data is not in this repository, because these are real people's titles. Download `RLKWiC.zip` yourself:

```
python -m evals.real_recordings.rlkwic RLKWiC.zip --people p2,p5 --out results.jsonl
```

`--show` prints real titles on your screen. Results hold only numbers.

## Results, 2026-12-24

59,996 events from eight people, 9 to 34 active days each. Nothing failed.

**Drafted jobs.** The first run made up jobs. The desktop calls a page "Orders - Google Chrome" and the browser extension calls
it "Orders", and OpenWorkGraph took that for two steps. The invented offices gave both the same title, so no test had shown it.

| | Before | After |
| --- | --- | --- |
| One page taken for a job (seen 476, 202 and 5 times) | 3 | 0 |
| Going back and forth between a program and its tools or ChatGPT (seen 20 and 173 times) | 1 | 2 |
| Playing a video (seen 3 times) | 0 | 1 |

The two in the middle row really happened, but they are ways of working rather than jobs with a result. Five people got no draft. That
seems right for research, study and job hunting, but nobody marked repeated jobs in this data, so missed ones cannot be counted.

**Finding a project's work.** `get_goal_context` was asked "Continue my work on ⟨project name⟩" for the 41 projects with at least
100 events and at most 80% of a person's work:

| | Projects |
| --- | --- |
| At least half of the events shown were marked with that project | 13 |
| Some, but less than half | 11 |
| None of them | 13 |
| Nothing shown | 4 |

On average 41% of the events shown belonged to the project, against 13% for events picked at random. This is weak. The match is on
words, and a project's name is often not in any title: "Driving licence" was done in German. People also forgot to
switch projects, so some marks are wrong.

**The same with an AI doing the searching.** Eight fresh Claude workers each got one or two people's OpenWorkGraph and 3 calls per project,
and had to name up to 8 windows that belong to it. Half had the version before `related_words` and `windows`, half the version with
them; they were not told which. The 18 projects were picked by rule: the most windows used almost only for that project. A window
is right if at least half of its events were marked with the project.

| | Before | After |
| --- | --- | --- |
| Right windows, of those named | 103 of 130 (79%) | 114 of 140 (81%) |
| Projects with no right window | 2 of 18 | **0 of 18** |
| Projects' own windows named, of 135 | 25 | 30 |
| Calls used, of 54 | 52 | 47 |

More right windows for 6 projects, fewer for 1 (p = 0.125), one run each: a sign, not proof. The clearest gain is a course done in
German that was not found at all before. A capable AI already made up for much of the word matching by searching again. The scoring
rules were written before the answers were seen; afterwards browser names were cut from titles and repeats counted once, for both
versions. Without that it is 101 of 131 against 114 of 140, and 3 projects against 0. In the version tested, the window list came later in the
reply.

**With reasons, and with and without OpenWorkGraph.** Until here the loader put the text people copied into window titles, which OpenWorkGraph never
does. The tables above still have that fault; from here on it is fixed, and a copy names the window it came from. The version that also says when an
extra step is needed read the same 59,996 events: nothing failed, no draft was a single page, and the slowest answer took 10 seconds. It drafts three
jobs again. One changed from a five-step loop seen 20 times to moving between two windows of the same program 80 times, which is still a way of
working and not a job. The project table above becomes 14, 11, 12 and 4.

Then the last 30% of each person's days was hidden, and Claude workers had to prepare the work on the 15 projects of six people that go on in
that part (at least 100 events before, 60 after). Another worker played the person: from the earlier events it typed 40 to 90 words per project,
with file names, which is better than most people would explain. One worker per half of the projects and per row, at most 3 calls per project. Right
means that it was used for that project in the hidden days; day and hours come from the person's own marks (hours within 0.5 or a factor of 1.5).

| | Files and pages to reopen, right of named | Projects with none right | Programs and sites, right of named | Last day worked on it, right / wrong / unknown | Hours in two weeks |
| --- | --- | --- | --- | --- | --- |
| Typed explanation only | 8 of 20 | 11 of 15 | 39 of 53 | 0 / 0 / 15 | 0 / 0 / 15 |
| Typed and OpenWorkGraph, default privacy | 25 of 39 | 5 of 15 | 48 of 56 | 11 / 4 / 0 | 9 / 6 / 0 |
| Typed and OpenWorkGraph, everything on | 25 of 40 | 6 of 15 | 50 of 58 | 10 / 5 / 0 | 12 / 3 / 0 |
| *With the loader's fault:* project's name and OpenWorkGraph | 21 of 29 | 7 of 15 | 37 of 40 | 7 / 5 / 3 | 7 / 3 / 5 |
| *With the loader's fault:* typed and OpenWorkGraph | 25 of 43 | 4 of 15 | 52 of 62 | 11 / 4 / 0 | 11 / 4 / 0 |

Default privacy against typed only: more right files for 9 projects, fewer for none (p = 0.004), and 14 wrong ones against 12. Everything on means Full
detail and copied text that AI apps may read, kept for 30 days: 365 copies. It made no difference that chance cannot explain, but no worker opened the
copied text, although replies said 16 times that there was some. The questions can be answered from titles, so this does not show what copied text is
worth. There are no meeting transcripts in this data. A project name such as "Reviewer" or "New Proposals" that is in no title finds nothing without
an explanation.

The rules were written first; afterwards some names were matched more loosely, the same for all rows ("Windows Photos" is "Photos"). Without that the
first three rows are 5, 25 and 25 files and 32, 42 and 45 programs. Reading cost about 9,000 tokens per project with OpenWorkGraph and a few hundred
without. This is about knowing where the work was left, not about doing it well.

**Size and speed.** The plain recording of one person's month or two is 6,600 to 650,000 characters. The busiest does not fit in one
conversation, so an AI should read some days, not everything. The slowest answer took 10 seconds, on a busy computer.

## With and without OpenWorkGraph, 2026-12-25

Can an AI take over someone's work without being told anything? 30 fresh frontier workers (Claude), one per person and set-up, were asked about
35 projects of six real people. For each project: pick the 8 windows that belong to it out of 24 (guessing gives a third), and
say which of six the person used last. A worker got at most 4 calls per project. The questions, limits and scoring in
[`takeover.py`](takeover.py) were committed before any answer.

| The AI had | Right windows, of 280 | Projects with all 8 right, of 35 | Where they left off, of 23 | Calls |
| --- | --- | --- | --- | --- |
| Only the project's name | 224 (80%) | 10 | 4 | 0 |
| The person's own short description | 228 (81%) | 10 | 7 | 0 |
| **OpenWorkGraph** | **271 (97%)** | **27** | **21** | 132 |
| Both | 255 (91%) | 22 | 21 | 134 |
| The same recording as a plain text file it could search | 273 (98%) | 30 | 19 | 95 |

- **A recording of the work helps a lot.** OpenWorkGraph beat the name alone, and beat the person's description, on 23 projects and
  lost on none (p < 0.001 each). A good AI guesses which windows fit from their titles, but not where someone left off.
- **OpenWorkGraph's own search did not beat plain text search.** It was better on 1 project and worse on 4 (p = 0.375), with 39% more calls
  and 64% more text read. In this test the benefit came from having the recording, not from how OpenWorkGraph arranges it.
- **Adding the description to OpenWorkGraph did not help.** It did worse on 10 projects and better on 1 (p = 0.012). We do not know
  why; each set-up ran once per person.
- For the three projects that took the most time, asked for two people, nobody got all three. OpenWorkGraph named 4 of 6, the text file 5,
  the other two 1.

![The same numbers as a bar chart](../../docs/images/real-work-test.svg)

The descriptions are the short tags people typed for the study, so a real briefing could do better. This tests knowing what belongs to
the work and where it stopped, not doing the work. Projects of one person are not fully independent, so the p-values are somewhat
too good. A check of all 30 transcripts found no worker that used anything but its own sheet and tool; three cut their tool's
output short, and two calls timed out. Numbers per project: [`results/2026-12-25-takeover.jsonl`](results/2026-12-25-takeover.jsonl).

### A second round, after making the search shorter

The first round showed why the text file was quicker. OpenWorkGraph refused to search its own short lines (19 of 266 calls were lost
that way), and could look for only one word at a time. Now `get_workflow_trace` with `detail='plain'` takes a query, and
`invoice|bill` finds either word. Repeating the searches that workers had made for four people gave about 180,000 characters
instead of 477,000, with every match instead of the first 25.

Then 15 fresh workers got new, harder questions: each project's next eight windows, which were used less, and 2 calls per
project instead of 4. 27 projects of five people; rules committed first.

| The AI had | Right windows, of 216 | Where they left off, of 19 | Characters read |
| --- | --- | --- | --- |
| OpenWorkGraph before the change | 199 (92%) | 15 | 971,000 |
| OpenWorkGraph after it | 205 (95%) | 14 | 736,000 |
| The plain text file | 203 (94%) | 17 | 544,000 |

After the change workers read 24% less. They were better on 7 projects and worse on 2, which can be chance (p = 0.18). **None of the
three is shown to be better than another.** All used every call. Five calls after the change were refused for searching more than 24
words at once; the limit is now 100, which this round did not test. Four workers were cut off by a usage limit and continued
later with the calls they had left. Numbers: [`results/2026-12-25-takeover-round-2.jsonl`](results/2026-12-25-takeover-round-2.jsonl).

## Limits

- The recorder was another program. Clicks, typing and away time are missing, so buttons that send something cannot be seen and
  steps are harder to recognise than in a real OpenWorkGraph recording.
- A visit's length is the time to the next window, at most 5 minutes. The study's own windows were left out.
- We decided by looking which drafts are real work. The title fix was made after seeing this data.
