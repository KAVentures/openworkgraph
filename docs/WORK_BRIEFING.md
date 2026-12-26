# The first-day briefing

An AI app connected to OpenWorkGraph should not need you to explain your work. `get_work_briefing` gives it what a new
colleague would pick up in the first days:

- **Jobs:** work seen at least 3 times on 2 days, with its usual steps, how often each step was seen, what was checked
  before something was sent or submitted, and steps that only happen sometimes.
- **When an occasional step is needed:** always the same few customers, a word in a title, a weekday, a name not seen
  before, or something looked up too late. If nothing recorded explains it, the draft says so and the AI asks you.
- **What could be better:** checks that sometimes come only after sending, cases that wait for days and copying between
  programs.
- **Where the time goes:** the jobs ranked by total time, and which never needed an extra step. A place to start when
  deciding where AI could help. The total is the usual length times the number of cases. It does not show that an AI can
  or may do the job.
- **Open questions:** what watching cannot tell, such as when an occasional step is needed.
- **Regular documents** and longer recent work that belongs to no job.
- **What you confirmed:** your rules and procedures. They win over a draft.

Both start with `in_short`: each job in plain numbered steps, the way a colleague would say it. The counts, times and
examples after it are for checking.

`get_goal_context` also returns the draft that shares words with the task, as `drafted_procedure`. Shared words are not
meaning, and the same job can have quite other words. So `other_jobs_seen` lists the other jobs in short, and the
AI is told first to decide whether the request is one of them, and to say so and ask when it is not. A draft
starts with the words it was found by and the words of the task it does not have. It is left out of questions about a certain time.

## Drafts, not rules

Drafts are counted from recorded windows and buttons by fixed rules. No AI model is used, and drafts are worked out again
on every read, so nothing is stored. Words that change from case to case, such as a customer or an invoice number, are
shown as `…`. The exception is a step needed only for the same few customers: they are named, or shown as placeholders
where your settings hide names.

Under **AI apps → What your AI remembers → How you seem to work** you can confirm a draft or say it is not how you
work. You can also do this in a chat. Your answer is saved like any procedure and replaces the draft. Delete it to get
the draft back.

## Checking a draft

A draft can be wrong, or a job can be missing. `get_workflow_trace` with `detail="plain"` gives an AI the recording itself:
one short line per window, with the buttons pressed, grouped and interpreted by nobody. The dates of a draft's `examples`
show single cases; whole weeks show how often a step really happens. It follows the same access, history and redaction
settings as every trace.

## What it needs

Recording must be on, and you say yes to one question: **Let your AI learn how you work?** Your AI, or the setup command,
opens it in your browser with `ask_to_learn_how_i_work`. The dashboard asks the same on
**Today**, and connects your AI apps too. The page lists exactly what a yes changes:

- keep 90 days of history, if you did not choose how long yourself or chose only the current session. It never shortens
  what you keep;
- turn on AI access, at the detail level you use now (redacted unless you changed it);
- let AI apps read all saved history until you turn that off.

A no changes nothing, and AI apps are told not to ask again for a week. The same holds after you turn AI access off. You can
always change your mind: click **Turn on AI** at the top of the dashboard, or tell your AI to turn it on.

An AI app can open the page but not answer it through OpenWorkGraph: the page has a one-time code that the app never
receives, valid for 10 minutes. This cannot stop a program that already controls your computer or browser as you.

## Limits

- It shows what was done. A reason it gives is only what went together in the recording, so the AI should ask whether it
  is right. An amount, a phone call or a decision in someone's head is not recorded.
- A bad habit looks like a good one, and a rare exception may be missing.
- A step seen before is not permission to do it again. `changes_something` marks buttons that look like sending or
  saving; an unmarked step may change something too.
- Counts are minimums. Unusual or unfinished runs are left out, and two jobs worked at the same time can be missed or
  joined. A "sometimes" step can also be an interruption, which is why it is a question.
- An outside name can still appear when it is the same in every run, for example a job done for one customer. Names are
  replaced by placeholders at the redacted detail level, as everywhere else.
- A private app, such as a personal messenger, is never named. The draft only says in how many cases one was used in
  between, so the AI can ask what is done there.
- If a job's main window gets a new name, it counts as a new draft.
- A step right before or after a job is included when it comes with most runs and is mostly used there. An occasional step
  needs 4 or 5 visits before its window is named.
- A job done about six times a month can be missed or lack its first step. A long pause without the computer, such as a
  phone call, can cut a job short.
- Work done less than 3 times gets no draft. It is still in the trace.
- It reads the newest 25,000 events. The hosted ChatGPT connection does not include it.
