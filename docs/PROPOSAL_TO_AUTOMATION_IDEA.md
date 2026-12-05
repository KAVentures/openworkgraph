# Tracking a reviewed AI proposal as an automation idea

See `EXTERNAL_AI_PROPOSAL_CONTRACT.md` for the proposal format and review.

`POST /v1/automation-pipeline/from-proposal` (local dashboard session, JSON up
to 16 MiB) takes `{"title", "evidence", "evidence_sha256", "proposal"}`, re-runs
the structural review server-side (a client-asserted review is never accepted)
and creates an automation-pipeline idea with source kind
`external_ai_proposal`. The idea keeps the goal text as its description and a
`proposal_review` summary of digests and counts; the evidence and other
proposal sections are not stored. The idea then follows the normal
assess → approve → project → journey flow; nothing is authorized by creation.

In the dashboard, the automation pipeline card has an **Add from an AI
proposal** section: choose the exported `WORKFLOW_EVIDENCE.json` and the
proposal JSON, name the idea, and choose **Check and add idea**. Files are read
in the browser and sent only to the local workspace.
