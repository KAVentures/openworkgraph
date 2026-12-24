# What your AI remembers

Correct your AI once, and every AI app connected to OpenWorkGraph on this computer can get it right next time.

1. You correct the AI, or say how you always want something done.
2. It shows you the exact wording and asks whether to remember it.
3. After you agree, it saves the rule with `remember_rule`, under a topic such as "supplier invoices", under an
   existing saved procedure, or as a rule that always applies.
4. The next time a task or your current work shares words with that topic, `get_goal_context` and
   `get_current_work_context` return the rule as `saved_knowledge`. The AI does not have to look for it. Saved
   procedures that fit come back the same way.

See and delete everything under **Connect AI → What your AI remembers**.

## Limits

- Nothing is learned silently. Rules are never taken from recorded work, pages or messages. OpenWorkGraph refuses a
  rule without `user_confirmed`, but it relies on the AI app to have really asked you.
- A rule guides the AI. It is not permission to act and not company policy, and OpenWorkGraph does not enforce it.
- Matching compares words, not meaning. Up to ten other saved titles are listed, so the AI can still open them.
- Rules are stored on this computer and returned only while AI access is on. At the redacted detail level, names and
  identifiers inside a rule are replaced by placeholders before an AI app sees it.
- Removing a rule also removes its earlier wording. A written procedure keeps its earlier versions until you delete
  the procedure.
- The hosted ChatGPT connection does not include these rules.
