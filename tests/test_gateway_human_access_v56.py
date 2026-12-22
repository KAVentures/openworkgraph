from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from gateway.auth import Principal
from gateway.hardening import HardeningSettings
from gateway.human_access import HumanAccessSettings
from gateway.human_enterprise_app import create_human_enterprise_app
from gateway.settings import PRODUCT_VERSION, GatewaySettings


class FakeVerifier:
    def __init__(self, claims: dict[str, dict[str, Any]]) -> None:
        self.claims = claims

    def verify(self, token: str) -> dict[str, Any]:
        if token not in self.claims:
            raise ValueError("invalid token")
        return dict(self.claims[token])


def _settings(tmp_path):
    return GatewaySettings(
        database_url=f"sqlite:///{tmp_path / 'gateway.db'}",
        admin_token="admin-secret",
        enrollment_token="enrollment-secret",
    )


def _human_settings() -> HumanAccessSettings:
    return HumanAccessSettings(
        issuer="https://idp.example.test",
        audience="openworkgraph",
        jwks_url="https://idp.example.test/jwks",
        organization_claim="org",
        actor_claim="actor",
        groups_claim="groups",
        group_scope_map={
            "eng-managers": frozenset({"team:engineering:evidence:read"}),
            "org-auditors": frozenset({"org:evidence:read"}),
            "aggregate-analysts": frozenset({"aggregate:read"}),
            "pseudonymous-analysts": frozenset({"pseudonymous:evidence:read"}),
        },
        self_read_enabled=True,
        aggregate_min_actors=3,
        pseudonym_key="p" * 64,
    )


def _claims(actor: str, groups: list[str] | None = None) -> dict[str, Any]:
    return {
        "sub": f"subject-{actor}",
        "org": "acme",
        "actor": actor,
        "groups": groups or [],
    }


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _seed(app, actors: list[str]) -> None:
    db = app.state.db
    for index, actor in enumerate(actors):
        principal = Principal(
            token_id=f"seed-{actor}",
            token_type="device",
            organization_id="acme",
            actor_id=actor,
            device_id=f"device-{actor}",
            scopes=frozenset({"evidence:write"}),
        )
        events = [
            {
                "event_id": f"common-{actor}",
                "observed_at": f"2026-09-15T10:{index:02d}:00+00:00",
                "event_type": "app_focus",
                "app": "Docs",
                "session_id": f"session-{actor}",
                "duration_seconds": 30,
                "metadata": {"safe": True},
            }
        ]
        if index < 2:
            events.append(
                {
                    "event_id": f"rare-{actor}",
                    "observed_at": f"2026-09-15T11:{index:02d}:00+00:00",
                    "event_type": "app_focus",
                    "app": "RareApp",
                    "session_id": f"session-{actor}",
                    "duration_seconds": 10,
                    "metadata": {},
                }
            )
        db.insert_events(principal, events)


def _seed_others(app, count: int = 3) -> None:
    """Colleagues who never use Docs, so Docs is not something everybody does."""
    for index in range(count):
        principal = Principal(token_id=f"seed-other-{index}", token_type="device", organization_id="acme",
                              actor_id=f"other-{index}", device_id=f"device-other-{index}",
                              scopes=frozenset({"evidence:write"}))
        app.state.db.insert_events(principal, [{
            "event_id": f"other-{index}", "observed_at": f"2026-09-15T12:{index:02d}:00+00:00",
            "event_type": "app_focus", "app": "Slack", "session_id": f"session-other-{index}",
            "duration_seconds": 30, "metadata": {},
        }])


def _app(tmp_path):
    verifier = FakeVerifier(
        {
            "alice": _claims("alice"),
            "manager": _claims("manager", ["eng-managers"]),
            "auditor": _claims("auditor", ["org-auditors"]),
            "aggregate": _claims("analyst", ["aggregate-analysts"]),
            "pseudo": _claims("analyst", ["pseudonymous-analysts"]),
        }
    )
    return create_human_enterprise_app(
        settings=_settings(tmp_path),
        hardening=HardeningSettings(),
        human_access=_human_settings(),
        verifier=verifier,
    )


def test_human_access_is_optional_and_does_not_replace_service_auth(tmp_path):
    app = create_human_enterprise_app(
        settings=_settings(tmp_path),
        hardening=HardeningSettings(),
        human_access=HumanAccessSettings(),
    )
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["version"] == PRODUCT_VERSION
        assert health.json()["human_oidc_enabled"] is False

        human = client.get("/v1/human/me", headers=_headers("anything"))
        assert human.status_code == 503

        service = client.post(
            "/v1/admin/integration-tokens",
            headers=_headers("admin-secret"),
            json={"organization_id": "acme", "scopes": ["evidence:read"]},
        )
        assert service.status_code == 200
        token = service.json()["token"]
        trace = client.get("/v1/workflow-trace", headers=_headers(token))
        assert trace.status_code == 200


def test_self_team_and_org_scopes_are_enforced(tmp_path):
    app = _app(tmp_path)
    with TestClient(app) as client:
        _seed(app, ["alice", "bob", "carol"])
        set_team = client.put(
            "/v1/admin/access/acme/actors/alice/teams",
            headers=_headers("admin-secret"),
            json={"teams": ["engineering"]},
        )
        assert set_team.status_code == 200

        own = client.get("/v1/human/workflow-trace", headers=_headers("alice"))
        assert own.status_code == 200
        assert own.json()["human_access_mode"] == "self"
        assert {row["actor_id"] for row in own.json()["rows"]} == {"alice"}

        forbidden = client.get(
            "/v1/human/workflow-trace?actor_id=bob",
            headers=_headers("alice"),
        )
        assert forbidden.status_code == 403

        team = client.get(
            "/v1/human/workflow-trace?actor_id=alice",
            headers=_headers("manager"),
        )
        assert team.status_code == 200
        assert team.json()["human_access_mode"] == "team"

        outside_team = client.get(
            "/v1/human/workflow-trace?actor_id=carol",
            headers=_headers("manager"),
        )
        assert outside_team.status_code == 403

        org = client.get(
            "/v1/human/workflow-trace?actor_id=carol",
            headers=_headers("auditor"),
        )
        assert org.status_code == 200
        assert org.json()["human_access_mode"] == "organization"


def test_aggregate_scope_uses_complete_week_buckets_rounding_and_no_exact_cohort_size(tmp_path):
    app = _app(tmp_path)
    with TestClient(app) as client:
        _seed(app, ["alice", "bob", "carol"])
        _seed_others(app)

        too_low = client.get(
            "/v1/human/aggregate/patterns?min_actors=2",
            headers=_headers("aggregate"),
        )
        assert too_low.status_code == 422

        response = client.get(
            "/v1/human/aggregate/patterns?since=2026-09-13T12:00:00Z&until=2026-09-21T12:00:00Z",
            headers=_headers("aggregate"),
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["minimum_actors"] == 3
        assert payload["actor_identifiers_returned"] is False
        assert payload["aggregate_window"] == "complete_utc_iso_weeks"
        assert payload["effective_since"].startswith("2026-09-14T00:00:00")
        assert payload["effective_until"].startswith("2026-09-20T23:59:59")
        assert payload["values_rounded"] is True
        assert "cohort_actor_count" not in payload
        assert payload["cohort_meets_minimum"] is True
        docs = next(row for row in payload["patterns"] if row["app"] == "Docs")
        assert docs["actors"] == 3
        assert docs["events"] == 5
        assert docs["duration_seconds"] == 900.0
        assert not any(row["app"] == "RareApp" for row in payload["patterns"])
        assert all("actor_id" not in row for row in payload["patterns"])


def test_aggregate_suppresses_entire_cohort_without_revealing_exact_size(tmp_path):
    app = _app(tmp_path)
    with TestClient(app) as client:
        _seed(app, ["alice", "bob"])
        response = client.get("/v1/human/aggregate/patterns", headers=_headers("aggregate"))
        assert response.status_code == 200
        payload = response.json()
        assert payload["suppressed"] is True
        assert payload["patterns"] == []
        assert payload["cohort_meets_minimum"] is False
        assert "cohort_actor_count" not in payload


def test_pseudonymous_scope_replaces_identity_fields_and_paginates(tmp_path):
    app = _app(tmp_path)
    with TestClient(app) as client:
        _seed(app, ["alice", "bob", "carol"])
        first = client.get(
            "/v1/human/pseudonymous/workflow-trace?limit=2",
            headers=_headers("pseudo"),
        )
        assert first.status_code == 200
        first_payload = first.json()
        assert first_payload["pseudonymized"] is True
        assert first_payload["pseudonymization_is_anonymization"] is False
        assert first_payload["rows"]
        assert first_payload.get("next_cursor")
        for row in first_payload["rows"]:
            assert row["actor_id"].startswith("actor_")
            assert row["device_id"].startswith("device_")
            assert row["session_id"].startswith("session_")
            assert row["actor_id"] not in {"alice", "bob", "carol"}

        second = client.get(
            "/v1/human/pseudonymous/workflow-trace",
            params={"limit": 2, "cursor": first_payload["next_cursor"]},
            headers=_headers("pseudo"),
        )
        assert second.status_code == 200
        second_payload = second.json()
        first_ids = {row["event_id"] for row in first_payload["rows"]}
        second_ids = {row["event_id"] for row in second_payload["rows"]}
        assert first_ids.isdisjoint(second_ids)
        assert all(row["actor_id"].startswith("actor_") for row in second_payload["rows"])


def test_human_me_exposes_effective_scope_not_raw_oidc_subject(tmp_path):
    app = _app(tmp_path)
    with TestClient(app) as client:
        response = client.get("/v1/human/me", headers=_headers("manager"))
        assert response.status_code == 200
        payload = response.json()
        assert payload["raw_subject_exposed"] is False
        assert payload["principal_id"].startswith("oidc:")
        assert "team:engineering:evidence:read" in payload["scopes"]
        assert "subject-manager" not in str(payload)


def test_aggregate_queries_cannot_split_rounded_actor_buckets():
    from gateway.human_access import _aggregate_request_floor, _coarse_count

    for minimum in (3, 4, 5, 6, 8, 10, 12, 101, 999, 1000):
        assert _aggregate_request_floor(minimum, None) == minimum
        for request in range(3, 1001):
            effective = _aggregate_request_floor(minimum, request)
            assert effective >= max(minimum, request)
            if effective > minimum:
                assert (_coarse_count(effective - 1, minimum=minimum)
                        < _coarse_count(effective, minimum=minimum))


def test_aggregate_stricter_minimum_does_not_identify_fourth_contributor(tmp_path):
    app = _app(tmp_path)
    with TestClient(app) as client:
        _seed(app, ["alice", "bob", "carol", "david"])
        _seed_others(app)

        def report(request):
            result = client.get("/v1/human/aggregate/patterns", headers=_headers("aggregate"),
                                params={"since": "2026-09-14T00:00:00Z", "until": "2026-09-21T00:00:00Z",
                                        "min_actors": request})
            assert result.status_code == 200
            return result.json()

        assert report(3)["patterns"]
        four = report(4)
        assert four == report(5)
        assert four["minimum_actors"] == 5
        assert not four["patterns"]
        eight = report(8)  # more than the seven people in the window
        assert eight["suppressed"] and not eight["patterns"]
