"""The dashboard has to notice a newer version, whatever kind of release is the latest one."""
from __future__ import annotations

import json
from io import BytesIO
from types import SimpleNamespace

import pytest

from server import update_check


@pytest.mark.parametrize(("latest", "newer"), [
    ("v0.126.0", True), ("build-v0.126.0-464b72877d84", True), ("build-v0.125.1-000000000000", True),
    ("v0.125.0", False), ("build-v0.125.0-464b72877d84", False), ("build-v0.124.0-e4bcb650da6f", False),
    ("nightly", False), ("build-", False), ("", False),
])
def test_automatic_builds_and_versions_are_both_read(latest, newer):
    assert update_check.is_newer_version(latest, "0.125.0") is newer


def test_the_dashboard_shows_a_plain_version_number(monkeypatch):
    release = {"tag_name": "build-v0.126.0-464b72877d84",
               "html_url": "https://github.com/KAVentures/openworkgraph/releases/tag/build-v0.126.0-464b72877d84"}
    monkeypatch.setattr(update_check, "current_version", lambda: "0.125.0")
    monkeypatch.setattr(update_check, "urlopen", lambda *_a, **_k: BytesIO(json.dumps(release).encode()))
    monkeypatch.setattr(update_check, "_CACHE", None)
    status = update_check.update_status(force=True)
    assert status["update_available"] is True and status["latest_version"] == "0.126.0"


@pytest.mark.parametrize(("owner", "file"), [(0, "OpenWorkGraph-macOS.pkg"), (501, "OpenWorkGraph-macOS.dmg"), (None, "OpenWorkGraph-macOS.dmg")])
def test_a_mac_is_offered_the_kind_of_download_it_was_installed_with(owner, file, monkeypatch):
    class App:
        def stat(self):
            if owner is None:
                raise FileNotFoundError
            return SimpleNamespace(st_uid=owner)

    monkeypatch.setattr(update_check.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(update_check._installed_by_package, "__defaults__", (App(),))
    assert update_check.installer_url().endswith("/latest/download/" + file)
