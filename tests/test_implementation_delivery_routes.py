"""Static module allowlist regression; no new API or write capability."""
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from server import implementation_delivery_routes as routes


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(routes.router)
    return TestClient(app)


@pytest.mark.parametrize("name", sorted(routes.MODULES))
def test_exact_static_module_served(client, name):
    response = client.get("/implementation_delivery_" + name + ".js")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/javascript")
    assert response.headers["cache-control"] == "no-store"
    assert response.content == (routes.DASHBOARD / ("implementation_delivery_" + name + ".js")).read_bytes()


def test_unknown_module_and_write_refused(client):
    assert client.get("/implementation_delivery_unlisted.js").status_code == 404
    assert client.post("/implementation_delivery_study.js", json={}).status_code == 405


@pytest.mark.parametrize(("name", "filename"), [
    ("native_contract", "native_client_observation.mjs"),
    ("native_bundle", "native_client_observation_bundle.mjs"),
])
def test_exact_shared_native_modules_served(client, name, filename):
    response = client.get("/implementation_delivery_" + name + ".js")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/javascript")
    assert response.headers["cache-control"] == "no-store"
    assert response.content == (routes.DASHBOARD.parent / "shared" / filename).read_bytes()
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


def test_native_static_aliases_do_not_expose_general_shared_files(client):
    assert client.get("/implementation_delivery_native_config.js").status_code == 404
    assert client.get("/implementation_delivery_native_client_observation_bundle.mjs").status_code == 404


@pytest.mark.parametrize("name", ["manual_client", "manual_exchange", "manual_workbench",
    "ui_manual_coordinator", "ui_manual_roles"])
def test_manual_exercise_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_zip", "skill_library", "ui_skill_library",
    "skill_bundle", "ui_skill_bundle"])
def test_private_skill_library_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_batch", "ui_skill_batch"])
def test_missing_only_batch_review_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_fleet", "ui_skill_fleet"])
def test_fleet_review_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_remediation", "ui_skill_remediation"])
def test_remediation_preview_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_followup", "ui_skill_followup"])
def test_remediation_followup_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_mixed_review", "ui_skill_mixed_review"])
def test_mixed_remediation_review_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_mixed_fleet", "ui_skill_mixed_fleet"])
def test_mixed_fleet_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_shadow_roster", "ui_skill_shadow_roster"])
def test_shadow_roster_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_shadow_return", "ui_skill_shadow_return"])
def test_shadow_return_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_shadow_decision", "ui_skill_shadow_decision", "skill_shadow_checkpoint", "ui_skill_shadow_checkpoint"])
def test_shadow_implementation_review_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_shadow_preserved_source", "ui_skill_shadow_preserved_source"])
def test_preserved_source_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_portfolio", "ui_skill_portfolio"])
def test_company_portfolio_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_portfolio_owner", "ui_skill_portfolio_owner"])
def test_company_portfolio_owner_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_release_review", "ui_skill_release_review"])
def test_company_release_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_target_inspection", "ui_skill_target_inspection"])
def test_company_target_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_target_fleet", "ui_skill_target_fleet"])
def test_company_target_fleet_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_runtime_link", "ui_skill_runtime_link"])
def test_native_runtime_link_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_run_source", "ui_skill_run_source"])
def test_native_run_source_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_owner_evidence", "ui_skill_owner_evidence"])
def test_owner_evidence_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_runtime_comparison", "ui_skill_runtime_comparison"])
def test_runtime_comparison_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["skill_joint_improvement", "ui_skill_joint_improvement"])
def test_joint_improvement_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("name", ["joint_revision", "ui_joint_revision"])
def test_joint_revision_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405


@pytest.mark.parametrize("filename", ["ai_implementation_first_workflow.js", "ai_implementation_proposal_inspector.js"])
def test_revision_dependencies_are_exact_static_read_only_files(client, filename):
    response = client.get("/" + filename)
    assert response.status_code == 200
    assert response.content == (routes.DASHBOARD / filename).read_bytes()
    assert response.headers["cache-control"] == "no-store"
    assert client.post("/" + filename, json={}).status_code == 405


@pytest.mark.parametrize("name", ["revision_diff", "ui_revision_diff"])
def test_revision_diff_modules_have_no_write_route(client, name):
    assert client.post("/implementation_delivery_" + name + ".js", json={}).status_code == 405
