"""M4 teaching scenario, wheel closure and offline transport validation."""

import hashlib
import json
import stat
import zipfile
from pathlib import Path

import pytest
from packaging.requirements import Requirement

from scripts.lock_offline_dependencies import inspect_wheels
from scripts.offline_common import extract_bundle, sha, verify_directory
from toolkit.demo import run_demo

ROOT = Path(__file__).resolve().parents[1]


def test_demo_is_explicitly_fictional_and_reproducible(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "IDSOV_CONFIG", str(tmp_path / "unavailable-working-config.yaml")
    )
    report = run_demo(ROOT, tmp_path / "exercise")
    assert report["simulation"] and all(report["checks"].values())
    assert report["independent_human_review"] == "not_performed"
    assert not report["verification"]["authorization_current"]
    first, second = map(Path, report["run_directories"])
    for name in ["monthly.csv", "annual.csv", "coverage.csv"]:
        assert (first / "results" / name).read_bytes() == (
            second / "results" / name
        ).read_bytes()
    with pytest.raises(FileExistsError):
        run_demo(ROOT, tmp_path / "exercise")


def test_notebook_12_has_no_stored_execution_or_real_configuration():
    notebook = json.loads(
        (ROOT / "Notebooks/12_local_analysis_authorized_export.ipynb").read_text()
    )
    code = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    assert all(
        cell["outputs"] == [] and cell["execution_count"] is None for cell in code
    )
    text = json.dumps(notebook)
    assert "teaching_example.yaml" in text and "run_demo" in text
    assert "Completion checklist" in text and "Independent task" in text


def mini_wheel(
    directory, dependency=None, python=">=3.10", filename="sample-1.0-py3-none-any.whl"
):
    path = directory / filename
    body = (
        "Metadata-Version: 2.1\nName: sample\nVersion: 1.0\n"
        f"Requires-Python: {python}\n"
    )
    if dependency:
        body += f"Requires-Dist: {dependency}\n"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("sample-1.0.dist-info/METADATA", body)
        archive.writestr(
            "sample/_vendor/other-1.0.dist-info/METADATA", "vendored metadata"
        )
    return path


def test_wheel_metadata_ignores_vendored_metadata_and_checks_closure(tmp_path):
    path = mini_wheel(tmp_path)
    records = inspect_wheels(tmp_path, [Requirement("sample==1.0")], "windows-x64")
    assert records[0]["sha256"] == sha(path)
    mini_wheel(tmp_path, dependency="missing>=2")
    with pytest.raises(ValueError, match="Unsatisfied"):
        inspect_wheels(tmp_path, [Requirement("sample==1.0")], "windows-x64")
    mini_wheel(tmp_path, python=">=3.13")
    with pytest.raises(ValueError, match="Python"):
        inspect_wheels(tmp_path, [Requirement("sample==1.0")], "windows-x64")


def test_wrong_wheel_target_is_rejected(tmp_path):
    mini_wheel(tmp_path, filename="sample-1.0-cp312-cp312-manylinux_2_28_x86_64.whl")
    with pytest.raises(ValueError, match="target mismatch"):
        inspect_wheels(tmp_path, [Requirement("sample==1.0")], "windows-x64")


@pytest.fixture
def mini_bundle(tmp_path):
    body = b"public synthetic asset\n"
    manifest = {
        "schema_version": "idsov-offline-bundle-v1",
        "target": "windows-x64",
        "python": "3.12.12",
        "version": "2.0.0rc1",
        "source": {},
        "members": {"demo/fixture.txt": hashlib.sha256(body).hexdigest()},
    }
    files = {
        "demo/fixture.txt": body,
        "bundle_manifest.json": json.dumps(manifest).encode(),
    }
    return tmp_path / "bundle.zip", files, manifest


def write_bundle(path, files):
    with zipfile.ZipFile(path, "w") as archive:
        for name, body in files.items():
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, body)


def test_bundle_extract_verifies_exact_inventory_and_hashes(mini_bundle, tmp_path):
    path, files, manifest = mini_bundle
    write_bundle(path, files)
    destination = tmp_path / "extracted"
    assert extract_bundle(path, destination, sha(path)) == manifest
    assert verify_directory(destination) == manifest
    (destination / "extra").write_text("not reviewed")
    with pytest.raises(ValueError, match="Unexpected"):
        verify_directory(destination)


@pytest.mark.parametrize(
    "change",
    ["digest", "extra", "missing", "traversal", "reserved", "symlink", "schema"],
)
def test_invalid_bundle_cannot_be_installed(mini_bundle, tmp_path, change):
    path, files, manifest = mini_bundle
    if change == "digest":
        files["demo/fixture.txt"] = b"changed"
    elif change == "extra":
        files["private.txt"] = b"not in inventory"
    elif change == "missing":
        del files["demo/fixture.txt"]
    elif change in {"traversal", "reserved"}:
        files["../escape" if change == "traversal" else "NUL.txt"] = b"unsafe"
    elif change == "schema":
        manifest["schema_version"] = "unknown"
        files["bundle_manifest.json"] = json.dumps(manifest).encode()
    write_bundle(path, files)
    if change == "symlink":
        with zipfile.ZipFile(path, "a") as archive:
            info = zipfile.ZipInfo("link")
            info.create_system = 3
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            archive.writestr(info, b"elsewhere")
    with pytest.raises(ValueError):
        extract_bundle(path, tmp_path / "extracted")
    assert not (tmp_path / "escape").exists()


def test_reviewed_locks_match_pins_and_platform_inventory():
    for target in ["windows-x64", "linux-x64"]:
        lock = json.loads((ROOT / "locks" / f"cp312-{target}.json").read_text())
        assert lock["pins_sha256"] == sha(ROOT / "locks" / f"cp312-{target}.pins")
        assert lock["python"] == "3.12.12" and lock["target"] == target
        names = {p["name"] for p in lock["packages"]}
        assert {
            "pandas",
            "numpy",
            "pyyaml",
            "ipykernel",
            "nbclient",
            "nbformat",
        } <= names
        assert ("pywin32" in names) == (target == "windows-x64")
        assert all(
            len(p["sha256"]) == 64 and p["filename"].endswith(".whl")
            for p in lock["packages"]
        )


def test_network_isolation_uses_kernel_interfaces_not_mounted_sysfs(monkeypatch):
    from scripts import verify_offline_bundle as verifier

    monkeypatch.setattr(verifier.sys, "platform", "linux")
    monkeypatch.setattr(verifier.socket, "if_nameindex", lambda: [(1, "lo")])
    monkeypatch.setattr(verifier.os, "readlink", lambda _: "net:[test]")
    result = verifier.network_evidence()
    assert result["verified"] and result["interface_source"] == "socket.if_nameindex"
    monkeypatch.setattr(
        verifier.socket, "if_nameindex", lambda: [(1, "lo"), (2, "eth0")]
    )
    assert not verifier.network_evidence()["verified"]
