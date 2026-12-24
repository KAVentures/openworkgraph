# Earned freedom

An AI app starts every recurring job by preparing it and showing you. After it has done the job well several times, it may
ask to do that job alone. You decide in the chat; you do not need the dashboard.

1. **Ask first.** The AI prepares the work and carries out the steps that send, submit, pay, change or delete only after
   you agree. It then reports the case with `record_job_result`: unchanged, corrected, a mistake, or not reviewed.
2. **It may ask.** This needs 5 different cases in a row that you accepted unchanged, on at least 2 days, and steps you
   confirmed (see [The first-day briefing](WORK_BRIEFING.md)).
3. **Alone.** If you say yes, the AI saves it with `set_job_freedom` and the limits you named, such as "up to 500 euros".
   It still stops when a case is unusual, and tells you afterwards what it did.
4. **Back to ask first.** One correction or mistake does this, and so does changing the confirmed steps, or saying "show
   me first again". The count then starts over. "Not yet" also starts it over, so you are not asked after every case.

`get_goal_context` and `get_work_briefing` return the current level as `freedom` with each job.

- It counts for one job in one AI app. Connections that several apps may share, such as the local HTTP connection, stay at
  "ask first".
- OpenWorkGraph stores the result, the day and a fingerprint of the case name. Deleting the saved procedure deletes the
  record too. **Connect AI → What your AI remembers** shows what an app may do alone, with a button to take it back.

## What it is not

It is an agreement the AI is told to follow, not a lock. OpenWorkGraph does not carry out or block what an AI app does,
and the AI app itself reports the results and your answer. Keep the permission prompts in your AI app, and the limits in
your bank, mail and other systems, for anything that must never happen.
