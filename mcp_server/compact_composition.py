"""Single first-party composition root for compact local MCP transports.

Tool registration occurs once per process; no settings or manifest can import
arbitrary code. Existing tool implementations and runtime consent checks
remain authoritative. Settings are snapshotted for the advertised menu.
"""
from __future__ import annotations

import os
from shared.compact_mcp_catalog import process_intelligence_profile

from . import compact as _compact
from . import secure_runtime as _secure_runtime
from .automation_guidance import register_automation_guidance
from .compact_hardening import apply_compact_hardening
from .context_index import register_context_index
from .history_guard import install_history_guard
from .history_tools import register_history_tools
from .workflow_evidence_tools import register_workflow_evidence_tools
from .record_graph_tools import register_record_graph_tools
from .case_context_tools import register_case_context_tools
from .outcome_receipt_tools import register_outcome_receipt_tools
from .dispatch_tools import register_dispatch_tools
from .saved_knowledge import register_remember_rule
from .work_briefing import register_work_briefing
from .job_freedom import register_job_freedom
from .setting_change import register_setting_change
from .process_analysis_tools import register_process_analysis_tools
from .process_intelligence_tools import register_process_intelligence_tools
from server.process_intelligence_settings import tools_enabled as process_intelligence_tools_enabled
from server.open_work_mcp_settings import experimental_tools_enabled

install_history_guard(_secure_runtime)
apply_compact_hardening(_compact)
mcp = _compact.mcp

# Preserve the previous registrar order, transport-independent.
_governance = _compact._experimental_governance_enabled()
_open_work = experimental_tools_enabled()
_process_intelligence = process_intelligence_tools_enabled()
_process_profile = os.getenv("OWG_PROCESS_INTELLIGENCE_PROFILE", "full") if _process_intelligence else "full"
if _process_intelligence:
    process_intelligence_profile(_process_profile)  # fail fast on invalid operator settings
register_history_tools(mcp, _secure_runtime)
register_context_index(mcp, governance=_governance, open_work=_open_work,
                       process_intelligence=_process_intelligence, process_profile=_process_profile)
register_automation_guidance(mcp)
register_workflow_evidence_tools(mcp, _secure_runtime)
register_remember_rule(mcp, _secure_runtime)
register_work_briefing(mcp, _secure_runtime)
register_job_freedom(mcp, _secure_runtime)
register_setting_change(mcp, _secure_runtime)
register_record_graph_tools(mcp, _secure_runtime)
# Always listed, so agents can find the analyses; sharing is still checked on every call.
register_process_analysis_tools(mcp, _secure_runtime)
if _open_work:
    register_case_context_tools(mcp, _secure_runtime)
    register_outcome_receipt_tools(mcp, _secure_runtime)
    register_dispatch_tools(mcp, _secure_runtime)
# Existing owner-controlled process-sharing catalog gate.
if _process_intelligence:
    register_process_intelligence_tools(mcp, _secure_runtime, profile=_process_profile)

__all__ = ["mcp"]
