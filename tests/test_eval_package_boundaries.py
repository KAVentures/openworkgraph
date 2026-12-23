"""Development evaluation assets must not ship in runtime packages."""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_macos_release_omits_evaluations():
    release = (ROOT / "scripts/build_macos_release.sh").read_text(encoding="utf-8")
    bundle = (ROOT / "scripts/build_macos_app_bundle.sh").read_text(encoding="utf-8")
    assert "--exclude 'evals/'" in release
    assert "--exclude 'evals/'" in bundle
    assert "--exclude 'tests/'" in release
    assert "--exclude 'tests/'" in bundle


def test_windows_distribution_omits_evaluations():
    script = (ROOT / "scripts/build_windows_release.ps1").read_text(encoding="utf-8")
    assert '"/XD"' in script
    assert '"evals"' in script.split('"/XD"', 1)[1].split("\n", 1)[0]


def test_docker_context_omits_evaluations():
    ignores = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    assert "evals" in ignores and "tests" in ignores
    vercel = (ROOT / "Dockerfile.vercel").read_text(encoding="utf-8")
    assert "COPY evals" not in vercel


def test_release_ci_checks_actual_payloads():
    release = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
    assert 'test ! -d "$PAYLOAD/evals"' in release
    assert "Test-Path $EvalDir" in release


def test_no_installer_or_package_includes_the_optional_addons():
    def text(path):
        return (ROOT / path).read_text(encoding="utf-8")

    for path in ("scripts/build_macos_release.sh", "scripts/build_macos_app_bundle.sh",
                 "platform/distribution/launchers/START_ON_MAC.command"):
        assert "--exclude '/addons/'" in text(path), path
    for path in ("scripts/build_windows_release.ps1", "platform/distribution/launchers/START_ON_WINDOWS.ps1"):
        assert '"addons"' in text(path).split('"/XD"', 1)[1].split("\n", 1)[0], path
    assert " addons " in text("platform/distribution/launchers/START_ON_LINUX.sh").split("EXCLUDES=(", 1)[1].split(")")[0]
    assert "addons" in text(".dockerignore").splitlines()
    release = text(".github/workflows/release.yml")
    assert 'test ! -d "$PAYLOAD/addons"' in release and 'Join-Path $Payload "addons"' in release


def test_the_python_package_leaves_the_optional_addons_out():
    config = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'exclude = ["addons*"]' in config.split("[tool.setuptools.packages.find]", 1)[1].split("\n[", 1)[0]
    setuptools = pytest.importorskip("setuptools")
    packages = setuptools.find_namespace_packages(str(ROOT), exclude=["addons*"])
    assert "server" in packages and not [name for name in packages if name.startswith("addons")]
