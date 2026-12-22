# Does a local model answer better with OWG? A small synthetic check

This runs one local model on 24 questions about a made-up fortnight of office
work, three times each: without OWG, with OWG's raw trace, and with OWG's goal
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

The tasks, key and grader were committed (`73220897d`) before the model was
run on them.

## Run it

Start any OpenAI-compatible model server on `127.0.0.1`, then:

    python -m evals.local_value.run --out DIR --model-url http://127.0.0.1:8099/v1 --model NAME
    python -m evals.local_value.grade DIR

The runner refuses model addresses other than `127.0.0.1`. OWG runs in a
temporary folder and never touches an existing installation.
