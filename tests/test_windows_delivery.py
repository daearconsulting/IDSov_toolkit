"""Frozen builds must preserve exact binding, consent and readable provenance."""

import json
import shutil
from pathlib import Path

import pytest

from toolkit import runner
from toolkit.windows_runtime import (
    frozen_identity,
    read_manifest,
    safe_member,
    sha,
    verify_app,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def app(tmp_path):
    root = tmp_path/"Application with spaces"
    root.mkdir()
    (root / "idsov-engine.exe").write_bytes(b"compiled engine fixture")
    (root / "python312.dll").write_bytes(b"native runtime fixture")
    data = {
        "schema_version": "idsov-windows-app-v1",
        "python": "3.12.12",
        "source": {
            "commit": None,
            "dirty": True,
            "toolkit_sources": {"runner.py": "a" * 64},
        },
        "simulation_only": True,
        "independent_human_review": "not_performed",
        "members": {p.name: sha(p) for p in root.iterdir()},
    }
    (root/"app-manifest.json").write_text(json.dumps(data), encoding="utf-8")
    return root


def test_frozen_identity_binds_executable_and_relocates(app, tmp_path, monkeypatch):
    monkeypatch.setattr(runner.sys, "frozen", True, raising=False)
    monkeypatch.setattr(runner.sys, "executable", str(app / "idsov-engine.exe"))
    first = runner.code_identity()
    assert first["kind"] == "frozen_directory" and first["sources"]
    moved = tmp_path/"Relocated \u00e9\u57ce"
    shutil.copytree(app, moved)
    monkeypatch.setattr(runner.sys, "executable", str(moved / "idsov-engine.exe"))
    assert frozen_identity()["source_digest"] == first["source_digest"]
    executable = moved/"idsov-engine.exe"
    executable.write_bytes(b"different compiled engine")
    with pytest.raises(ValueError, match="digest mismatch"):
        runner.code_identity()
    # Even an explicitly re-inventoried build has a different bound scope digest.
    manifest = read_manifest(moved / "app-manifest.json")
    manifest["members"][executable.name] = sha(executable)
    (moved/"app-manifest.json").write_text(json.dumps(manifest))
    assert frozen_identity()["source_digest"] != first["source_digest"]


@pytest.mark.parametrize(
    "change", ["extra", "missing", "dll", "schema", "review", "simulation", "collision"]
)
def test_changed_application_rejected(app, change):
    manifest = read_manifest(app / "app-manifest.json")
    if change == "extra":
        (app/"private.txt").write_text("not approved for delivery")
    elif change == "missing":
        (app/"python312.dll").unlink()
    elif change == "dll":
        (app/"python312.dll").write_bytes(b"altered runtime")
    else:
        if change == "collision":
            manifest["members"]["PYTHON312.DLL"] = "b" * 64
        else:
            field = {
                "schema": "schema_version",
                "review": "independent_human_review",
                "simulation": "simulation_only",
            }[change]
            manifest[field] = False
        (app/"app-manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        verify_app(app)


@pytest.mark.parametrize(
    "path",
    [
        "../escape",
        "x/../y",
        "C:/windows",
        "data:stream",
        "NUL.txt",
        "x\\y",
        "name.",
        "a//b",
    ],
)
def test_application_paths_fail_closed(path):
    with pytest.raises(ValueError):
        safe_member(path)


def test_timezone_names_are_legal_and_duplicate_keys_are_not(tmp_path):
    assert str(safe_member("tzdata/zoneinfo/Etc/GMT+1")) == "tzdata/zoneinfo/Etc/GMT+1"
    path = tmp_path / "duplicate.json"
    path.write_text('{"members":{},"members":{}}')
    with pytest.raises(ValueError, match="Duplicate"):
        read_manifest(path)


def test_packaging_lock_preserves_workflow_versions():
    lock = json.loads((ROOT/"delivery/windows/cp312-build.json").read_text())
    assert lock["pins_sha256"] == sha(ROOT/"delivery/windows/cp312-build.pins")
    expected = json.loads((ROOT/"locks/cp312-windows-x64.json").read_text())
    packages = {p["name"]: p for p in lock["packages"]}
    old = {p["name"]: p for p in expected["packages"]}
    for name in runner.RUNTIME_PACKAGES:
        name = name.lower()
        assert packages[name] == old[name]
    assert (
        not {"geopandas", "scipy", "matplotlib", "openpyxl", "ipykernel"}
        & packages.keys()
    )
