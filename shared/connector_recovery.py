"""What an administrator can do about a connector's state or error code.

Fixed sentences chosen by code: no provider text, identifiers or credentials. Shared by the local
feed inventory and the Gateway job list, so both give the same advice.
"""
from __future__ import annotations

RECONNECT = ("Sign in to this provider again under Business system sign-in, or install the renewed credential, "
             "then create or rebind the feed. Nothing was read past the checkpoint.")
CREDENTIAL = ("The stored credential is missing or is no longer the one this feed was approved with. Restore it, or "
              "use the reviewed credential rotation where offered, then enable the feed again. The checkpoint is kept.")
ACCESS = ("The provider refused the read. Check that the credential has not expired and still has the approved "
          "read-only permissions, then run the window again. The checkpoint did not move.")
DEFINITION = ("The approved source definition or schema changed. Review the change with the source owner and create a "
              "new feed for it. The checkpoint did not move.")
RETRY = ("The provider could not be reached or did not finish in time. Run the window again; the checkpoint did not "
         "move, so nothing is skipped.")
CONTENT = ("The provider's answer did not match what this feed was approved to read. Check for a changed field, report "
           "or mapping at the source before running the window again. The checkpoint did not move.")
BUDGET = ("The window holds more than one run may read. Create a feed with a shorter window or a narrower selection. "
          "The checkpoint did not move.")

_EXACT = {
    "provider_rate_limited": "The provider asked for a pause. The next run after the cooldown repeats the same window.",
    "provider_rate_limited_or_pending": "The provider asked for a pause. The next run after the cooldown repeats the same window.",
    "provider_retry_cooldown": "The provider asked for a pause. Wait for the cooldown to end; the same window is then read.",
    "provider_clock_behind_requested_window":
        "This computer's clock is ahead of the provider's by more than the feed's overlap, so recent events could be "
        "skipped. Correct the date and time on this computer and run the window again. The checkpoint did not move.",
    "clock_before_checkpoint":
        "This computer's clock is earlier than the feed's checkpoint. Correct the date and time, then run again.",
    "retention_or_source_failed_source_changed_retained_event":
        "The source now reports different details for an event that is already retained. Nothing was changed or added, "
        "and the feed stays at its checkpoint until this is settled: review the record at the source, then create a new "
        "feed to retain the current version.",
    "retention_or_source_failed_inspect_checkpoint":
        "The window could not be saved. Check free disk space and that the local event log opens, compare the checkpoint "
        "shown here with the last success, then run the window again. Repeated events are recognised.",
    "expired_routine_intent_requires_reconciliation":
        "A run stopped before it finished. Use the feed's reconciliation action to close it, then run the window again.",
    "rest_run_in_progress": "Another run holds this feed. Wait for it to finish.",
    "rest_run_invalidated":
        "The feed was changed while it was being read, so nothing was saved. Review the current revision, then run again.",
    "retained_integrity_hold_requires_reviewed_release":
        "The retained data failed an integrity check. Review and release the hold before enabling the feed.",
    "dataset_deleted": "The retained event log was deleted. Create a new feed to start again.",
    "slack_history_mutation_notice_unsupported":
        "Slack returned an edit or deletion notice that this feed does not record. The checkpoint did not move. Review the "
        "channel at the source and create a new feed that starts after that message.",
}

_ENDINGS = ((("_reconnect_required", "_grant_unavailable", "_grant_scope_mismatch"), RECONNECT),
            (("credential_changed_reconfigure_required", "_credential_unavailable", "_secret_unavailable",
              "_token_unavailable", "connector_secret_file_unavailable"), CREDENTIAL),
            (("access_denied", "_auth_failed", "_scope_missing", "_scope_mismatch", "_principal_mismatch",
              "_identity_mismatch", "_principal_changed_during_read", "_selected_source_unavailable"), ACCESS),
            (("_source_definition_changed", "_requires_new_profile", "_metadata_changed_requires_review",
              "_column_missing_or_type_changed"), DEFINITION),
            (("transport_failure", "provider_http_failure", "time_budget_exceeded"), RETRY),
            (("budget_exceeded",), BUDGET))


def feed_step(code: str | None) -> str | None:
    """The next step for a local feed error code."""
    if not isinstance(code, str) or not code:
        return None
    if code in _EXACT:
        return _EXACT[code]
    for endings, text in _ENDINGS:
        if code.endswith(endings):
            return text
    return CONTENT


_JOB = {
    "operator_paused": "An administrator paused this job. Resume it when reads should continue.",
    "expired_lease_requires_reconciliation":
        "The worker did not report back in time, so its result is unknown. On the worker's computer, make sure the old "
        "worker has stopped, check its outbox and the feed's checkpoint, then resume the job.",
    "cancelled_active_lease":
        "The job was paused while a worker held it, so its result is unknown. On the worker's computer, make sure the "
        "old worker has stopped, check its outbox and the feed's checkpoint, then resume the job.",
    "worker_uncertain":
        "The worker could not tell whether its last window was saved. On the worker's computer, compare the feed's "
        "checkpoint with the last successful report and reconcile any unfinished run, then resume the job.",
    "repeated_failures":
        "The source could not be read several times in a row. Open the feed on the worker's computer to see the exact "
        "error and what to do about it, then resume the job. The checkpoint did not move.",
    "local_profile_unavailable":
        "The feed is disabled, missing, or its credential is absent or was changed on the worker's computer. Restore or "
        "rotate the credential there, then resume the job, or rebind it if the feed has a new revision.",
    "local_profile_changed":
        "The feed on the worker's computer is no longer the approved revision. Review it, then rebind this job to the "
        "new revision.",
    "local_schedule_conflict":
        "The same feed also has a local schedule on the worker's computer. Remove that schedule, then resume the job.",
    "local_recording_paused": "Recording is paused on the worker's computer. Resume recording there.",
    "source_failed":
        "The last read failed and will be tried again. Open the feed on the worker's computer to see the exact error. "
        "The checkpoint did not move.",
    "rate_limited": "The provider asked for a pause. The job continues by itself after the cooldown.",
    "invalid_outbox":
        "The worker's saved receipt cannot be read. Inspect its outbox on the worker's computer before restarting it.",
    "workspace_unavailable":
        "The feed has an unfinished run on the worker's computer. Reconcile it there before the next read.",
}


def job_step(paused_reason: str | None, last_code: str | None = None, readiness: str | None = None) -> str | None:
    """The next step for a Gateway connector job: why it is paused, else what the worker or last run reported."""
    if paused_reason:
        return _JOB.get(paused_reason, "The job is paused. Review its history before resuming it.")
    return _JOB.get(readiness or "") or _JOB.get(last_code or "")


__all__ = ["feed_step", "job_step"]
