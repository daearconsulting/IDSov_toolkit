"""Build an allowlisted, self-contained wheel bundle from an existing platform lock.

This command never resolves or downloads dependencies. Online wheel preparation
is explicit in lock_offline_dependencies.py.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

if __package__:
    from .offline_common import read_json, sha, verify_directory
else:
    from offline_common import read_json, sha, verify_directory

ROOT = Path(__file__).resolve().parents[1]


def build(target, lock_path, wheelhouse, destination):
    destination = Path(destination).absolute()
    if destination.exists():
        raise FileExistsError("Refusing to overwrite an offline bundle")
    lock = read_json(lock_path)
    if lock["schema_version"] != "idsov-wheel-lock-v1" or lock["target"] != target:
        raise ValueError("Wheel lock target/version mismatch")
    if sha(ROOT / "locks"/f"cp312-{target}.pins") != lock["pins_sha256"]:
        raise ValueError("Dependency pins changed after locking")
    asset_lock = read_json(ROOT/"locks/demo-assets.json")
    if (
        asset_lock["schema_version"] != "idsov-demo-assets-v1"
        or asset_lock["simulation"] is not True
    ):
        raise ValueError("Invalid teaching-asset lock")
    for name, expected_hash in asset_lock["members"].items():
        if sha(ROOT/name) != expected_hash:
            raise ValueError(f"Teaching asset changed after locking: {name}")
    import importlib.metadata as metadata

    for name, version in [
        ("pip", "25.2"),
        ("setuptools", "80.9.0"),
        ("wheel", "0.45.1"),
    ]:
        if metadata.version(name) != version:
            raise ValueError(f"Build environment requires {name}=={version}")
    actual = {p.name for p in Path(wheelhouse).glob("*.whl")}
    if actual != {p["filename"] for p in lock["packages"]}:
        raise ValueError("Wheelhouse inventory differs from reviewed lock")
    for package in lock["packages"]:
        if sha(Path(wheelhouse) / package["filename"]) != package["sha256"]:
            raise ValueError(f"Wheel digest mismatch: {package['name']}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="idsov-build-", dir=destination.parent
    ) as temporary:
        temporary = Path(temporary)
        source = temporary/"source"
        source.mkdir()
        (source / "toolkit").mkdir()
        for path in sorted((ROOT/"toolkit").glob("*.py")):
            (source / "toolkit"/path.name).write_text(
                path.read_text(encoding="utf-8-sig"), encoding="utf-8", newline="\n"
            )
        for name in ["pyproject.toml", "LICENSE"]:
            (source / name).write_text(
                (ROOT/name).read_text(encoding="utf-8-sig"),
                encoding="utf-8",
                newline="\n",
            )
        bundle = temporary / "bundle"
        (bundle/"wheelhouse").mkdir(parents=True)
        env = dict(
            os.environ,
            SOURCE_DATE_EPOCH="1767225600",
            PIP_NO_INDEX="1",
            PIP_DISABLE_PIP_VERSION_CHECK="1",
        )
        source_digest = hashlib.sha256(
            json.dumps(
                {
                    p.relative_to(source).as_posix(): sha(p)
                    for p in sorted(source.rglob("*"))
                    if p.is_file()
                },
                sort_keys=True,
            ).encode()
        ).hexdigest()
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "wheel",
                "--no-index",
                "--no-deps",
                "--no-build-isolation",
                "--wheel-dir",
                str(bundle / "wheelhouse"),
                str(source),
            ],
            check=True,
            env=env,
        )
        toolkit_wheels = list((bundle/"wheelhouse").glob("*.whl"))
        if len(toolkit_wheels) != 1:
            raise ValueError("Expected exactly one toolkit wheel")
        wheel = toolkit_wheels[0]
        version = re.search(
            r'^version = "([^"]+)"', (ROOT/"pyproject.toml").read_text(), re.M
        )[1]
        for package in lock["packages"]:
            shutil.copyfile(
                Path(wheelhouse)/package["filename"],
                bundle/"wheelhouse"/package["filename"],
            )
        (bundle/"locks").mkdir()
        shutil.copyfile(lock_path, bundle/"locks/dependencies.json")
        shutil.copyfile(
            ROOT/"locks/demo-assets.json", bundle/"locks/demo-assets.json"
        )
        requirements = [
            f"{p['name']}=={p['version']} --hash=sha256:{p['sha256']}"
            for p in lock["packages"]
        ]
        requirements.append(
            f"tribal-data-sovereignty-toolkit=={version} --hash=sha256:{sha(wheel)}"
        )
        (bundle/"requirements.lock").write_text(
            "\n".join(sorted(requirements)) + "\n", encoding="utf-8"
        )
        assets = [
            "locks/demo-assets.json",
            "config/teaching_example.yaml",
            "config/teaching_second_nation.yaml",
            "config/policies/teaching_river.yaml",
            "config/policies/teaching_mountain.yaml",
            "config/registries/teaching_river.json",
            "config/registries/teaching_mountain.json",
            "examples/data/synthetic_pdsi.csv",
            "examples/data/README.md",
            "examples/workflows/drought_summary.yaml",
            "examples/workflows/runtime-lock.json",
            "examples/expected/drought_summary/annual.csv",
            "examples/expected/drought_summary/coverage.csv",
            "examples/expected/drought_summary/reference.py",
            "examples/expected/drought_summary/README.md",
            "Notebooks/12_local_analysis_authorized_export.ipynb",
        ]
        for name in assets:
            target_path = bundle/"demo"/name
            target_path.parent.mkdir(parents=True, exist_ok=True)
            if name.endswith(".ipynb"):
                notebook = read_json(ROOT / name)
                for cell in notebook["cells"]:
                    if cell["cell_type"] == "code":
                        cell["outputs"] = []
                        cell["execution_count"] = None
                target_path.write_text(
                    json.dumps(notebook, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8",
                )
            else:
                shutil.copyfile(ROOT/name, target_path)
        for name in [
            "operator_start.md",
            "operator_start.html",
            "maintainer_delivery.md",
            "windows_packaging.md",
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
        ]:
            (bundle / "docs").mkdir(exist_ok=True)
            shutil.copyfile(ROOT/"docs"/name, bundle/"docs"/name)
        for name in [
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
        ]:
            (bundle/"Forms").mkdir(exist_ok=True)
            shutil.copyfile(ROOT/"Forms"/name, bundle/"Forms"/name)
        (bundle/"scripts").mkdir()
        for name in [
            "offline_common.py",
            "install_offline.py",
            "verify_offline_bundle.py",
            "reproduce_offline.py",
        ]:
            shutil.copyfile(ROOT/"scripts"/name, bundle/"scripts"/name)
        shutil.copyfile(ROOT/"LICENSE", bundle/"LICENSE")
        for relative in [
            "pyproject.toml",
            "LICENSE",
            *[f"toolkit/{p.name}" for p in (source/"toolkit").glob("*.py")],
        ]:
            copied = bundle/"source"/relative
            copied.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source/relative, copied)
        manifest = {
            "schema_version": "idsov-offline-bundle-v1",
            "target": target,
            "python": "3.12.12",
            "version": version,
            "source": {
                "toolkit_wheel_sha256": sha(wheel),
                "source_digest": source_digest,
                "human_independent_review": "not_performed",
            },
            "members": {
                p.relative_to(bundle).as_posix(): sha(p)
                for p in sorted(bundle.rglob("*"))
                if p.is_file()
            },
        }
        (bundle/"bundle_manifest.json").write_text(
            json.dumps(manifest, sort_keys=True, indent=2) + "\n", encoding="utf-8"
        )
        verify_directory(bundle)
        archive_path = temporary/"bundle.zip"
        with zipfile.ZipFile(
            archive_path, "w", compression=zipfile.ZIP_STORED
        ) as archive:
            for path in sorted(bundle.rglob("*")):
                if not path.is_file():
                    continue
                info = zipfile.ZipInfo(
                    path.relative_to(bundle).as_posix(), date_time=(1980, 1, 1, 0, 0, 0)
                )
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                with path.open("rb") as source_file, archive.open(info, "w") as output:
                    shutil.copyfileobj(source_file, output, 1024 * 1024)
        if os.name == "nt":
            os.rename(archive_path, destination)
        else:
            os.link(archive_path, destination)
    digest = sha(destination)
    Path(str(destination) + ".sha256").write_text(
        f"{digest}  {destination.name}\n", encoding="utf-8"
    )
    print(json.dumps({"bundle": str(destination), "sha256": digest, "target": target}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, choices=["windows-x64", "linux-x64"])
    parser.add_argument("--lock", required=True, type=Path)
    parser.add_argument("--wheelhouse", required=True, type=Path)
    parser.add_argument("--destination", required=True, type=Path)
    args = parser.parse_args()
    build(args.target, args.lock, args.wheelhouse, args.destination)


if __name__ == "__main__":
    main()
