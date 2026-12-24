# Real recordings

The other benchmarks invent an office, and an invented office is tidier than real work. This one loads a public recording of
eight real knowledge workers into a temporary OpenWorkGraph and looks at what comes out. No AI model is used.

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
| Playing a video (seen 3 times) | not noted | 1 |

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

**Size and speed.** The plain recording of one person's month or two is 6,600 to 650,000 characters. The busiest does not fit in one
conversation, so an AI should read some days, not everything. The slowest answer took 10 seconds, on a busy computer.

## Limits

- The recorder was another program. Clicks, typing and away time are missing, so buttons that send something cannot be seen and
  steps are harder to recognise than in a real OpenWorkGraph recording.
- A visit's length is the time to the next window, at most 5 minutes. The study's own windows were left out.
- We decided by looking which drafts are real work. The title fix was made after seeing this data.
