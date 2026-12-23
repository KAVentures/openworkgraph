# The first-day briefing

An AI app connected to OpenWorkGraph should not need you to explain your work. `get_work_briefing` gives it what a new
colleague would pick up in the first days:

- **Jobs:** work seen at least 3 times on 2 days, with its usual steps, how often each step was seen, what was checked
  before something was sent or submitted, and steps that only happen sometimes.
- **Open questions:** what watching cannot tell, such as when an occasional step is needed.
- **Regular documents** and longer recent work that belongs to no job.
- **What you confirmed:** your rules and procedures. They win over a draft.

`get_goal_context` also returns the draft that fits the task, as `drafted_procedure`.

## Drafts, not rules

Drafts are counted from recorded windows and buttons by fixed rules. No AI model is used, and drafts are worked out again
on every read, so nothing is stored. Words that change from case to case, such as a customer or an invoice number, are
shown as `…`.

Under **Connect AI → What your AI remembers → How you seem to work** you can confirm a draft or say it is not how you
work. You can also do this in a chat. Your answer is saved like any procedure and replaces the draft. Delete it to get
the draft back.

## What it needs

1. Recording is on, and history is kept for more than the current session (**History** tab).
2. AI access is on, and AI apps may read saved history (**History** tab).

These stay your choice. The briefing's `setup` says which one is missing.

## Limits

- It shows what was done, not why. A bad habit looks like a good one, and a rare exception may be missing.
- A step seen before is not permission to do it again. `changes_something` marks buttons that look like sending or
  saving; an unmarked step may change something too.
- Counts are minimums. Unusual or unfinished runs are left out, and two jobs worked at the same time can be missed or
  joined. A "sometimes" step can also be an interruption, which is why it is a question.
- An outside name can still appear when it is the same in every run, for example a job done for one customer. Names are
  replaced by placeholders at the redacted detail level, as everywhere else.
- If a job's main window gets a new name, it counts as a new draft.
- It reads the newest 25,000 events. The hosted ChatGPT connection does not include it.
