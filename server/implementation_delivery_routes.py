"""Static local workbench modules for the prospective implementation study.

No data endpoints, persistence, provider access or model invocation are added.
The workbench processes selected local files in the browser.
"""
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

router = APIRouter()
DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard"
MODULES = frozenset({
    "study",
    "execution",
    "operator",
    "session",
    "ui_common",
    "ui_operator",
    "ui_reviewer",
    "ui_enrollment",
    "ui_ledger",
    "ui_coordinator",
    "workbench",
    "acceptance",
    "ui_acceptance",
    "native_inspection",
    "ui_native_inspection",
    "source_inspection",
    "ui_source_inspection",
    "audit",
    "audit_intake",
    "remediation",
    "ui_audit",
    "ui_audit_intake",
    "ui_audit_report",
    "measurement",
    "ui_measurement",
    "manual_client",
    "manual_exchange",
    "ui_manual_coordinator",
    "ui_manual_roles",
    "manual_workbench",
    "skill_zip",
    "skill_library",
    "ui_skill_library",
    "skill_bundle",
    "ui_skill_bundle",
    "skill_batch",
    "ui_skill_batch",
    "skill_fleet",
    "ui_skill_fleet",
    "skill_remediation",
    "ui_skill_remediation",
    "skill_followup",
    "ui_skill_followup",
    "skill_mixed_review",
    "ui_skill_mixed_review",
    "skill_mixed_fleet",
    "ui_skill_mixed_fleet",
    "skill_shadow_roster",
    "ui_skill_shadow_roster",
    "skill_shadow_return",
    "ui_skill_shadow_return",
    "skill_shadow_decision",
    "ui_skill_shadow_decision",
    "skill_shadow_checkpoint",
    "ui_skill_shadow_checkpoint",
    "skill_shadow_preserved_source",
    "ui_skill_shadow_preserved_source",
    "skill_portfolio",
    "ui_skill_portfolio",
    "skill_portfolio_owner",
    "ui_skill_portfolio_owner",
    "skill_owner_evidence",
    "ui_skill_owner_evidence",
    "skill_release_review",
    "ui_skill_release_review",
    "skill_target_inspection",
    "ui_skill_target_inspection",
    "skill_target_fleet",
    "ui_skill_target_fleet",
    "skill_runtime_link",
    "ui_skill_runtime_link",
    "skill_runtime_comparison",
    "ui_skill_runtime_comparison",
    "skill_joint_improvement",
    "ui_skill_joint_improvement",
    "joint_revision",
    "ui_joint_revision",
    "revision_diff",
    "ui_revision_diff",
    "skill_run_source",
    "ui_skill_run_source",
})


@router.get("/implementation_delivery_{name}.js", include_in_schema=False)
def implementation_study_module(name: str):
    if name in {"native_contract", "native_bundle"}:
        # Serve only the pinned shared pure observation contract. No directory
        # traversal or general shared-module exposure is supported.
        return FileResponse(
            DASHBOARD.parent / "shared" / (
                "native_client_observation.mjs" if name == "native_contract"
                else "native_client_observation_bundle.mjs"
            ),
            media_type="application/javascript",
            headers={"Cache-Control": "no-store"},
        )
    if name not in MODULES:
        raise HTTPException(404, "Unknown implementation study module")
    return FileResponse(
        DASHBOARD / ("implementation_delivery_" + name + ".js"),
        media_type="application/javascript",
        headers={"Cache-Control": "no-store"},
    )


# Exact aliases for two existing pure dashboard helper dependencies used by
# the operational revision module's relative ES module imports. These are
# the same static files as the existing dashboard authoring/inspector routes.
@router.get("/ai_implementation_first_workflow.js", include_in_schema=False)
def implementation_first_workflow_dependency():
    return FileResponse(DASHBOARD / "ai_implementation_first_workflow.js",
                        media_type="application/javascript", headers={"Cache-Control": "no-store"})


@router.get("/ai_implementation_proposal_inspector.js", include_in_schema=False)
def implementation_proposal_inspector_dependency():
    return FileResponse(DASHBOARD / "ai_implementation_proposal_inspector.js",
                        media_type="application/javascript", headers={"Cache-Control": "no-store"})
