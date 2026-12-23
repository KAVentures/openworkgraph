"""Read-only audit capture for one exact selected native skill fleet request.

The coordinator sends only the selected project request and original project
bundle, not the fleet roster or the private library. This command checks
all exact pins and runs the existing selected file audit. A unique run ID
distinguishes repeat observations with identical file states. The clock
and operator identity are declared by the local operator; the artifact
does not authenticate either or establish actual client deployment.
"""
from __future__ import annotations

import argparse
import time
from uuid import uuid4

from . import native_skill_local_io as io
from . import native_skill_project_bundle as bundles

REQUEST = "openworkgraph.native-skill-fleet-audit-request.v1"
CAPTURE = "openworkgraph.native-skill-fleet-audit-capture.v1"
FLAGS = (
    "project_identity_verified", "operator_identity_verified",
    "actual_installed_version_verified", "client_discovery_verified",
    "skill_invocation_verified", "client_permissions_verified",
    "deployment_verified", "business_outcome_verified",
    "source_authenticity_verified", "execution_authorized",
    "external_sharing_authorized",
)
MAX_MINUTE = 1_000_000_000
REQUEST_FIELDS = {
    "format", "scope_sha256", "project_id", "client", "bundle_sha256",
    "handoff_sha256", "intake_sha256", "opened_minute", "selected_package_count",
    "selected_packages", "includes_private_instruction_text", "other_projects_included",
    "read_only_audit_requested", *FLAGS, "request_sha256",
}


def flags():
    return dict.fromkeys(FLAGS, False)


def minute(value):
    io.require(type(value) is int and 0 <= value <= MAX_MINUTE,
               "Invalid declared local clock minute")
    return value


def selected_rows(checked):
    return [{
        "skill_name": p.row["skill_name"], "package_sha256": p.row["package_sha256"],
        "desired_skill_sha256": p.skill_member["sha256"],
        "desired_skill_bytes": p.skill_member["bytes"],
    } for p in checked.packages]


def validate_request(request, request_pin, checked):
    io.exact(request, REQUEST_FIELDS, "selected fleet audit request")
    io.verify(request, request_pin, REQUEST, "request_sha256")
    io.pin(request["scope_sha256"], "frozen fleet scope pin")
    minute(request["opened_minute"])
    info = checked.inspection
    io.require(request["project_id"] == info["project_id"]
               and request["client"] == info["client"]
               and request["bundle_sha256"] == info["bundle_sha256"]
               and request["handoff_sha256"] == info["handoff_sha256"]
               and request["intake_sha256"] == info["intake_sha256"],
               "Selected fleet request does not match exact original bundle")
    io.require(type(request["selected_package_count"]) is int
               and request["selected_package_count"] == len(checked.packages)
               and io.canonical(request["selected_packages"]) == io.canonical(selected_rows(checked)),
               "Selected fleet request population differs")
    io.require(request["includes_private_instruction_text"] is False
               and request["other_projects_included"] is False
               and request["read_only_audit_requested"] is True,
               "Unexpected selected fleet request assertions")
    bundles.require_false(request, FLAGS)
    return request


def capture_audit(request_path, request_pin, bundle_path, bundle_pin, handoff_pin,
                  intake_pin, operator_id, project=None, *, confirmed=False):
    io.require(confirmed is True, "Explicit selected read-only local audit required")
    operator_id = bundles.opaque(operator_id, "declared operator")
    checked = bundles.read_bundle_file(bundle_path, bundle_pin, handoff_pin)
    bundles.require_intake(checked, intake_pin)
    request = validate_request(io.read_json(request_path), request_pin, checked)
    before = minute(int(time.time() // 60))
    io.require(before >= request["opened_minute"],
               "Local clock precedes declared fleet scope opening")
    audit = bundles.audit_project(bundle_path, bundle_pin, handoff_pin, intake_pin,
                                  project, confirmed=True)
    after = minute(int(time.time() // 60))
    io.require(after >= before, "Local clock moved backward during audit")
    # Retain the start minute conservatively; the file audit itself is not
    # a transactional snapshot and its freshness is not independently proven.
    return io.seal(CAPTURE, {
        "scope_sha256": request["scope_sha256"], "request_sha256": request_pin,
        "project_id": request["project_id"], "operator_id": operator_id,
        "run_id": uuid4().hex, "declared_capture_minute": before,
        "audit": audit, "audit_sha256": audit["audit_sha256"],
        "fresh_local_read_declared": True, "local_clock_independently_verified": False,
        "includes_private_instruction_text": False, **flags(),
    }, "capture_sha256")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True)
    parser.add_argument("--request-sha256", required=True)
    parser.add_argument("--bundle", required=True)
    parser.add_argument("--bundle-sha256", required=True)
    parser.add_argument("--handoff-sha256", required=True)
    parser.add_argument("--intake-sha256", required=True)
    parser.add_argument("--operator-id", required=True)
    parser.add_argument("--project")
    parser.add_argument("--confirm-read-only-isolated-audit", required=True, action="store_true")
    args = parser.parse_args(argv)
    try:
        result = capture_audit(args.request, args.request_sha256, args.bundle,
                               args.bundle_sha256, args.handoff_sha256, args.intake_sha256,
                               args.operator_id, args.project,
                               confirmed=args.confirm_read_only_isolated_audit)
        print(io.canonical(result).decode("utf-8"))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, RecursionError, OverflowError):
        parser.exit(2, "Selected fleet audit refused. Check exact original request and bundle pins, local clock, declared operator and selected isolated project. No installation or invocation was performed.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
