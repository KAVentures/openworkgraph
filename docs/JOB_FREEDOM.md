# Earned freedom

An AI app starts every recurring job by preparing it and showing you. After it has done the job well several times, it may
ask to do that job alone. You decide in the chat; you do not need the dashboard.

1. **Ask first.** The AI prepares the work and carries out the steps that send, submit, pay, change or delete only after
   you agree. It then reports the case with `record_job_result`: unchanged, corrected, a mistake, or not reviewed.
2. **It looks again.** See below. An accepted case counts only after this.
3. **It may ask.** This needs 5 different cases in a row that you accepted unchanged, on at least 2 days, and steps you
   confirmed (see [The first-day briefing](WORK_BRIEFING.md)).
4. **Alone.** If you say yes, the AI saves it with `set_job_freedom` and the limits you named, such as "up to 500 euros".
   It still stops when a case is unusual, and tells you afterwards what it did.
5. **Back to ask first.** One correction or mistake does this, and so does changing the confirmed steps, or saying "show
   me first again". The count then starts over. "Not yet" also starts it over, so you are not asked after every case.

`get_goal_context` and `get_work_briefing` return the current level as `freedom` with each job.

- It counts for one job in one AI app. Connections that several apps may share, such as the local HTTP connection, stay at
  "ask first".
- OpenWorkGraph stores the result, the day, a fingerprint of the case name and, until the later look, the note. Deleting the saved procedure deletes the
  record too. **Connect AI → What your AI remembers** shows what an app may do alone, with a button to take it back.

## Did the work hold up?

People rarely tell their AI that they fixed something afterwards. So the AI finds out by looking at its own work again.

- **Note:** when it hands over a case, it saves in at most 100 words what it delivered, such as "total 9,850, delivery included", and
  the name of the file, record or mail.
- **Look:** the next time the job comes up, at least 12 hours later, `look_at_earlier_results` returns up to three of these notes. The
  AI opens the work with its own access and compares.
- **Outcome:** nothing changed, or only new information was added: the case counts. Something it delivered was corrected: the count starts
  over, and the AI can offer to keep the correction as a rule. If it cannot tell a correction from later news, it asks you one question.
- **Never opened:** if you did not say in the chat that you had seen the work, and no window with its name was in front on this
  computer, the case does not count.
- **Not reachable:** if the AI cannot open the work, a case you accepted in the chat still counts, but when it asks to work alone
  it is told to say so and to ask whether you had to fix any.

A note can hold names and amounts. It stays in the local database on this computer until the look, or 30 days at most. The AI app that wrote it
gets it back, no other app does. **Connect AI → What your AI remembers** shows how many there are and turns them off, which deletes them all.
Without notes, a case you accept in the chat counts straight away.

In a [test](../evals/work_held_up/README.md) with 37 corrected office documents, three Claude models found or asked about 37, 37 and 36, and took none of 32 harmless
changes for a correction. In 50 real Wikipedia edits that changed a fact, they noticed 49, 44 and 36. What a note leaves out cannot be found, unless the file keeps
earlier versions. The look does not keep an unreliable AI from ever working alone; it takes that back sooner.

## What it is not

It is an agreement the AI is told to follow, not a lock. OpenWorkGraph does not carry out or block what an AI app does,
and the AI app itself reports the results and your answer. Keep the permission prompts in your AI app, and the limits in
your bank, mail and other systems, for anything that must never happen.
