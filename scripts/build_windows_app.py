from __future__ import annotations

"""Build the W1 teaching-only directory application offline from locked wheels."""

import argparse
import json
import platform
import shutil
import subprocess
import sys
import time
import venv
import zipfile
from pathlib import Path

if __package__:
    from .install_offline import clean_environment
    from .offline_common import read_json, sha
else:
    from install_offline import clean_environment
    from offline_common import read_json, sha

ROOT = Path(__file__).resolve().parents[1]


def build(wheelhouse, work, destination):
    if sys.platform != "win32" or platform.python_version() != "3.12.12":
        raise ValueError("Build with Windows x64 CPython 3.12.12")
    if platform.machine().lower() not in {"amd64", "x86_64"}:
        raise ValueError("Windows x64 build required")
    work, destination = Path(work).absolute(), Path(destination).absolute()
    if (
        work.exists()
        or destination.exists()
        or Path(str(destination) + ".sha256").exists()
    ):
        raise FileExistsError("Choose new build and destination paths")
    lock_path = ROOT/"delivery/windows/cp312-build.json"
    lock = read_json(lock_path)
    pins = ROOT/"delivery/windows/cp312-build.pins"
    if lock["pins_sha256"] != sha(pins) or lock["python"] != platform.python_version():
        raise ValueError("Windows build lock changed or runtime differs")
    wheelhouse = Path(wheelhouse).resolve(strict=True)
    if {p.name for p in wheelhouse.glob("*.whl")} != {
        p["filename"] for p in lock["packages"]
    }:
        raise ValueError("Build wheel inventory differs from lock")
    for item in lock["packages"]:
        if sha(wheelhouse / item["filename"]) != item["sha256"]:
            raise ValueError("Build wheel digest mismatch")
    assets = read_json(ROOT / "locks/demo-assets.json")
    for name, expected in assets["members"].items():
        if sha(ROOT/name) != expected:
            raise ValueError(f"Teaching asset changed: {name}")
    work.mkdir(parents=True, exist_ok=False)
    (work / "logs").mkdir()
    source = work/"source"
    (source/"toolkit").mkdir(parents=True)
    for path in (ROOT/"toolkit").glob("*.py"):
        (source/"toolkit"/path.name).write_text(
            path.read_text("utf-8-sig"), encoding="utf-8", newline="\n"
        )
    for name in ("pyproject.toml", "LICENSE"):
        shutil.copyfile(ROOT/name, source/name)
    for folder, names in {
        "delivery/windows": [
            "cp312-build.json",
            "cp312-build.pins",
            "engine_entry.py",
            "idsov-engine.spec",
            "collect_notices.py",
            "test_clean_windows.ps1",
            "sandbox_bootstrap.ps1",
        ],
        "scripts": [
            "build_windows_app.py",
            "verify_windows_app.py",
            "test_windows_sandbox.ps1",
            "install_offline.py",
            "offline_common.py",
            "fetch_locked_wheels.py",
            "lock_offline_dependencies.py",
        ],
    }.items():
        (source/folder).mkdir(parents=True, exist_ok=True)
        for name in names:
            shutil.copyfile(ROOT/folder/name, source/folder/name)
    for name in [*assets["members"], "locks/demo-assets.json"]:
        target = source / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    env = clean_environment(work / "logs")
    env["SOURCE_DATE_EPOCH"] = "1767225600"
    env["PYINSTALLER_CONFIG_DIR"] = str(work / "pyinstaller-cache")
    build_env = work / "build-env"
    venv.EnvBuilder(with_pip=True).create(build_env)
    python = build_env/"Scripts/python.exe"
    requirements = work/"build-requirements.txt"
    requirements.write_text(
        "\n".join(
            f"{p['name']}=={p['version']} --hash=sha256:{p['sha256']}"
            for p in lock["packages"]
        )
        + "\n"
    )

    def run(command, label):
        with (work/"logs"/(label + ".log")).open("w", encoding="utf-8") as output:
            subprocess.run(
                [str(p) for p in command],
                env=env,
                cwd=work,
                stdout=output,
                stderr=subprocess.STDOUT,
                check=True,
            )

    started = time.perf_counter()
    run(
        [
            python,
            "-I",
            "-m",
            "pip",
            "install",
            "--no-index",
            "--no-deps",
            "--require-hashes",
            "--find-links",
            wheelhouse,
            "-r",
            requirements,
        ],
        "install",
    )
    run(
        [
            python,
            "-I",
            "-m",
            "pip",
            "wheel",
            "--no-deps",
            "--no-build-isolation",
            "--no-index",
            "--wheel-dir",
            work / "toolkit-wheel",
            source,
        ],
        "toolkit-wheel",
    )
    toolkit_wheel = next((work/"toolkit-wheel").glob("*.whl"))
    run(
        [
            python,
            "-I",
            "-m",
            "pip",
            "install",
            "--no-index",
            "--no-deps",
            toolkit_wheel,
        ],
        "toolkit-install",
    )
    env["IDSOV_BUILD_SOURCE"] = str(source)
    env["IDSOV_BUILD_DISTRIBUTIONS"] = json.dumps(
        [p["name"] for p in lock["packages"]] + ["tribal-data-sovereignty-toolkit"]
    )
    env["IDSOV_BINARY_ORIGINS"] = str(work/"binary-origins.json")
    run(
        [
            python,
            "-I",
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--distpath",
            work / "dist",
            "--workpath",
            work/"freeze",
            source/"delivery/windows/idsov-engine.spec",
        ],
        "freeze",
    )
    app = work/"dist/IDSov"
    for name in assets["members"]:
        target = app/"demo"/name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    (app/"demo/locks").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(
        ROOT/"locks/demo-assets.json", app/"demo/locks/demo-assets.json"
    )
    # pip's wheel-install locator contains private build-machine paths and is not
    # part of the original wheel. App provenance uses the wheel/manifest hashes.
    for locator in (app/"_internal").glob("*.dist-info/direct_url.json"):
        locator.unlink()
    shutil.copytree(
        source,
        app/"source",
        ignore=shutil.ignore_patterns("*.egg-info", "build", "__pycache__", "*.pyc"),
    )
    documents = {
        "docs": [
            "operator_start.md",
            "operator_start.html",
            "maintainer_delivery.md",
            "pilot_support_matrix.md",
            "pilot_acceptance.md",
            "quickstart.md",
            "teaching_guide.md",
            "reproduction_status.md",
            "offline_install.md",
            "reproducibility.md",
            "local_demo.md",
            "operator_readiness.md",
            "steward_review.md",
            "authorized_export.md",
            "windows_packaging.md",
        ],
        "Forms": [
            "project_brief.md",
            "framework_applicability.md",
            "collection_protocol.md",
            "evidence_and_approvals.md",
            "stewardship_handoff.md",
            "data_sovereignty_statement.md",
            "community_consent_framework.md",
            "ieee_2890_compliance_checklist.xlsx",
            "tribal_data_catalog.xlsx",
            "provenance_record.xlsx",
        ],
    }
    for folder, names in documents.items():
        # Explicit allowlists must never pick up newly added private notes/forms.
        (app/folder).mkdir()
        for name in names:
            shutil.copyfile(ROOT/folder/name, app/folder/name)
        shutil.copytree(app/folder, app/"source"/folder)
    shutil.copyfile(ROOT/"LICENSE", app/"LICENSE")
    shutil.copyfile(lock_path, app/"build-lock.json")
    run(
        [
            python,
            "-I",
            source/"delivery/windows/collect_notices.py",
            app,
            work/"binary-origins.json",
        ],
        "notices",
    )
    (app/"Start teaching demo.cmd").write_bytes(
        b'@echo off\r\n"%~dp0idsov-engine.exe" start-teaching\r\npause\r\n'
    )
    (app/"START_HERE.txt").write_text(
        "IDSov W1 teaching packaging proof\n"
        "Open Start teaching demo.cmd and choose SIMULATE.\n"
        "No real data or real approval is supported. Evidence is saved under your\n"
        "local IDSov/Exercises folder. Read docs/operator_start.html locally.\n"
        "This is not the W2 desktop interface or an ArcGIS toolbox.\n"
        "Do not bypass Windows warnings. This unsigned candidate is not a release.\n"
    )
    commit, dirty = None, None
    try:
        commit = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True
        ).strip()
        dirty = bool(
            subprocess.check_output(
                ["git", "-C", str(ROOT), "status", "--porcelain"], text=True
            ).strip()
        )
    except (OSError, subprocess.SubprocessError):
        pass
    manifest = {
        "schema_version": "idsov-windows-app-v1",
        "python": "3.12.12",
        "simulation_only": True,
        "independent_human_review": "not_performed",
        "source": {
            "commit": commit,
            "dirty": dirty,
            "toolkit_wheel_sha256": sha(toolkit_wheel),
            "toolkit_sources": {
                p.name: sha(p) for p in sorted((source / "toolkit").glob("*.py"))
            },
            "build_lock_sha256": sha(lock_path),
        },
        "members": {
            p.relative_to(app).as_posix(): sha(p)
            for p in sorted(app.rglob("*"))
            if p.is_file()
        },
    }
    (app/"app-manifest.json").write_text(
        json.dumps(manifest, sort_keys=True, indent=2) + "\n"
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive archive creation prevents accidentally replacing a reviewed build.
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for file in sorted(app.rglob("*")):
            if file.is_file():
                archive.write(file, file.relative_to(app).as_posix())
    Path(str(destination) + ".sha256").write_text(
        sha(destination) + "  " + destination.name + "\n"
    )
    report = {
        "status": "built",
        "application": str(app),
        "archive": str(destination),
        "sha256": sha(destination),
        "download_bytes": destination.stat().st_size,
        "installed_bytes": sum(p.stat().st_size for p in app.rglob("*") if p.is_file()),
        "build_work_bytes": sum(
            p.stat().st_size for p in work.rglob("*") if p.is_file()
        ),
        "build_seconds": time.perf_counter() - started,
        "independent_human_review": "not_performed",
    }
    (work/"build-report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheelhouse", required=True, type=Path)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--destination", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.wheelhouse, args.work, args.destination)))
