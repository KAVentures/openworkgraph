from pathlib import Path

from shared import package_identity as identity


def test_source_version_precedes_distribution_metadata(tmp_path, monkeypatch):
    file = tmp_path / "VERSION"
    file.write_text("0.123.1\n")
    def unexpected(name):
        raise AssertionError("source version must win")
    monkeypatch.setattr(identity, "distribution_version", unexpected)
    assert identity.product_version(file) == "0.123.1"


def test_distribution_fallback_and_mixed_installation_state(tmp_path, monkeypatch):
    versions = {"workflow-observer": "0.122.0"}
    monkeypatch.setattr(identity, "distribution_version", versions.get)
    missing = tmp_path / "VERSION"
    assert identity.product_version(missing) == "0.122.0"
    assert identity.installation_state() == "legacy"
    versions["openworkgraph"] = "0.123.1"
    assert identity.product_version(missing) == "0.123.1"
    assert identity.installation_state() == "legacy"
    del versions["workflow-observer"]
    assert identity.installation_state() == "current"
    versions.clear()
    assert identity.installation_state() == "missing"
    assert identity.product_version(missing) == "0.0.0"


def test_private_launcher_migration_precedes_install():
    root = Path(__file__).resolve().parents[1]
    launch = root / "platform" / "distribution" / "launchers"
    for filename in ("START_ON_MAC.command", "START_ON_WINDOWS.ps1"):
        source = (launch / filename).read_text(encoding="utf-8")
        assert "shared.package_identity" in source
        assert source.index("pip uninstall --python") < source.index("--reinstall-package openworkgraph") if filename.endswith(".command") else source.index("pip uninstall --python") < source.index('"--reinstall-package", "openworkgraph"')
        assert "workflow-observer" in source
