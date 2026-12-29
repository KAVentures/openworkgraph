"""Offline release checks. No signing material, Apple service or GitHub publication."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github/workflows/signed-release.yml").read_text(encoding="utf-8")
SIGNER = (ROOT / "scripts/build_macos_signed_pkg.sh").read_text(encoding="utf-8")


def test_signing_requires_explicit_choice_and_write_access_is_scoped():
    check, rest = WORKFLOW.split("  macos-signed-installer:", 1)
    assert "default: check-apple" in check
    assert "actions/checkout" not in check and "contents: read" in check
    assert "needs: apple-credentials" in rest
    build, publish = rest.split("  publish-signed-installers:", 1)
    assert "contents: write" not in check + build
    assert "if: inputs.operation == 'publish' && startsWith(github.ref, 'refs/tags/v')" in publish
    assert "contents: write" in publish
    assert "if: inputs.operation == 'build-both' || inputs.operation == 'publish'" in build


@pytest.mark.skipif(os.name != "posix", reason="Bash release tools")
@pytest.mark.parametrize("failure", ["app", "installer", "wrong_team", "malformed", "none"])
def test_package_requires_two_accepted_notarizations_and_matching_team(tmp_path, failure):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (tmp_path / "VERSION").write_text("1.2.3")
    dist = tmp_path / "dist"
    (dist / "OpenWorkGraph.app/Contents/Resources/openworkgraph/.runtime/python").mkdir(parents=True)
    signer = scripts / "sign.sh"
    signer.write_text(SIGNER.replace("/usr/bin/ditto", "ditto"))
    tools = tmp_path / "bin"
    tools.mkdir()
    for name in ("codesign", "ditto", "pkgbuild", "productsign", "pkgutil", "xcrun", "spctl", "shasum"):
        stub = tools / name
        stub.write_text('''#!/bin/bash
case "${0##*/}" in
  xcrun)
    echo "$1 $2" >> "$LOG"
    if [[ "$1" == notarytool ]]; then
      status=Accepted
      if [[ "$FAIL" == malformed ]]; then echo '{}'; exit 0; fi
      if [[ "$3" == *.zip && "$FAIL" == app || "$3" == *.pkg && "$FAIL" == installer ]]; then
        status=Invalid
      fi
      echo "{\\"status\\":\\"$status\\",\\"id\\":\\"11111111-2222-3333-4444-555555555555\\"}"
    fi ;;
  pkgutil)
    team="$APPLE_TEAM_ID"
    if [[ "$FAIL" == wrong_team ]]; then team=OTHER12345; fi
    echo "  1. Developer ID Installer: Fixture ($team)" ;;
  shasum) printf '%064d  package\\n' 0 ;;
  productsign) touch "$4" ;;
  spctl) echo "assessment" >> "$LOG" ;;
esac
''')
        stub.chmod(0o700)
    log = tmp_path / "steps"
    env = dict(PATH=str(tools) + os.pathsep + os.environ["PATH"], LOG=str(log), FAIL=failure,
               APPLE_TEAM_ID="OWG1234567", APPLE_ID="fixture", APPLE_APPLICATION_IDENTITY="fixture",
               APPLE_INSTALLER_IDENTITY="fixture", APPLE_APP_PASSWORD="never-log-this")
    result = subprocess.run(["bash", str(signer)], env=env, text=True, capture_output=True, timeout=30)
    assert "never-log-this" not in result.stdout + result.stderr
    steps = log.read_text().splitlines()
    expected = {"app": 0, "malformed": 0, "installer": 1, "wrong_team": 1, "none": 2}[failure]
    assert steps.count("stapler staple") == steps.count("stapler validate") == steps.count("assessment") == expected
    assert (result.returncode == 0) == (failure == "none"), result.stderr
    assert (dist / "OpenWorkGraph-macOS-v1.2.3.pkg.sha256").exists() == (failure == "none")


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Ubuntu publish step")
@pytest.mark.parametrize("case", ["valid", "wrong-tag", "moved-tag", "bad-hash", "wrong-head"])
def test_publish_step(tmp_path, case):
    import hashlib
    import textwrap

    script = textwrap.dedent(WORKFLOW.split("      - name: Replace release installer assets")[1].split("        run: |")[1])
    (tmp_path / "VERSION").write_text("1.2.3\n")
    assets = tmp_path / "signed-assets"
    assets.mkdir()
    for name in ("macOS.dmg", "macOS-v1.2.3.pkg", "Windows-Setup-v1.2.3.exe", "Windows-Enterprise-Setup-v1.2.3.exe"):
        asset = assets / ("OpenWorkGraph-" + name)
        asset.write_bytes(b"signed")
        digest = hashlib.sha256(asset.read_bytes()).hexdigest()
        asset.with_name(asset.name + ".sha256").write_text(f"{digest}  {asset.name}\r\n")
    if case == "bad-hash":
        asset.write_bytes(b"modified")
    mocks = """
    git() { echo "$HEAD_COMMIT"; }
    gh() {
      echo "$*" >> calls
      if [[ $1 == api ]]; then echo "$REMOTE_COMMIT"; fi
    }
    """
    result = subprocess.run(["bash", "-c", mocks + script], cwd=tmp_path, env={
        "PATH": "/usr/bin:/bin", "GITHUB_REPOSITORY": "example/project",
        "GITHUB_REF": "refs/tags/v0" if case == "wrong-tag" else "refs/tags/v1.2.3",
        "GITHUB_SHA": "original", "HEAD_COMMIT": "other" if case == "wrong-head" else "original",
        "REMOTE_COMMIT": "other" if case == "moved-tag" else "original",
    })
    log = tmp_path / "calls"
    assert (result.returncode == 0) == (case == "valid")
    assert (log.exists() and "release upload" in log.read_text()) == (case == "valid")
    if case == "valid":
        assert (assets / "OpenWorkGraph-macOS.pkg.sha256").read_text() == f"{digest}  OpenWorkGraph-macOS.pkg\n"
