"""Explicit online preparation of reviewed, exact-version platform wheel locks."""

from __future__ import annotations

import argparse
import email
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

from packaging.markers import default_environment
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name, parse_wheel_filename

TARGETS = {
    "windows-x64": ["win_amd64"],
    "linux-x64": [
        "manylinux_2_28_x86_64",
        "manylinux_2_27_x86_64",
        "manylinux_2_17_x86_64",
        "manylinux2014_x86_64",
        "manylinux_2_12_x86_64",
        "manylinux2010_x86_64",
        "manylinux_2_5_x86_64",
        "manylinux1_x86_64",
    ],
}
ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def inspect_wheels(wheelhouse, pins, target):
    expected = {canonicalize_name(r.name): r for r in pins}
    packages = {}
    for path in sorted(Path(wheelhouse).glob("*.whl")):
        name, version, _, tags = parse_wheel_filename(path.name)
        if name not in expected or str(version) != str(
            expected[name].specifier
        ).removeprefix("=="):
            raise ValueError(f"Unexpected wheel: {path.name}")
        if name in packages:
            raise ValueError(f"Duplicate wheel: {name}")
        if not any(
            (tag.platform in {*TARGETS[target], "any"})
            and (
                tag.interpreter in {"cp312", "py3"}
                or tag.abi == "abi3"
                and re.fullmatch(r"cp3[0-9]+", tag.interpreter)
                and int(tag.interpreter[2:]) <= 312
            )
            and tag.abi in {"cp312", "abi3", "none"}
            for tag in tags
        ):
            raise ValueError(f"Wheel target mismatch: {path.name}")
        with zipfile.ZipFile(path) as archive:
            entries = [
                n
                for n in archive.namelist()
                if n.endswith(".dist-info/METADATA") and len(Path(n).parts) == 2
            ]
            if len(entries) != 1:
                raise ValueError("Ambiguous wheel metadata")
            meta = email.message_from_bytes(archive.read(entries[0]))
        if canonicalize_name(meta["Name"]) != name or meta["Version"] != str(version):
            raise ValueError("Wheel name/metadata mismatch")
        if meta["Requires-Python"] and "3.12.12" not in SpecifierSet(
            meta["Requires-Python"]
        ):
            raise ValueError("Wheel does not support the locked Python version")
        packages[name] = {
            "name": name,
            "version": str(version),
            "filename": path.name,
            "sha256": sha(path),
            "requires_dist": meta.get_all("Requires-Dist", []),
        }
    if set(packages) != set(expected):
        raise ValueError(f"Missing wheels: {sorted(set(expected) - set(packages))}")
    environment = default_environment()
    environment.update(
        python_version="3.12",
        python_full_version="3.12.12",
        sys_platform="win32" if target == "windows-x64" else "linux",
        os_name="nt" if target == "windows-x64" else "posix",
        platform_system="Windows" if target == "windows-x64" else "Linux",
        platform_machine="AMD64" if target == "windows-x64" else "x86_64",
        extra="",
    )
    for package in packages.values():
        for text in package["requires_dist"]:
            req = Requirement(text)
            if req.url is not None:
                raise ValueError("Direct-URL dependencies need a separate review")
            if req.marker is not None and not req.marker.evaluate(environment):
                continue
            dependency = packages.get(canonicalize_name(req.name))
            if dependency is None or dependency["version"] not in req.specifier:
                raise ValueError(
                    f"Unsatisfied dependency: {package['name']} requires {req}"
                )
    return list(packages.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True, choices=TARGETS)
    parser.add_argument("--wheelhouse", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--fetch", action="store_true", help="Explicitly permit network preparation"
    )
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Refusing to replace an existing reviewed lock")
    path = ROOT / "locks" / f"cp312-{args.target}.pins"
    pins = [
        Requirement(line)
        for line in path.read_text().splitlines()
        if line and not line.startswith("#")
    ]
    if any(
        len(r.specifier) != 1 or not str(r.specifier).startswith("==") or r.marker
        for r in pins
    ):
        parser.error("Pins must be exact and unconditional")
    args.wheelhouse.mkdir(parents=True, exist_ok=True)
    if args.fetch:
        command = [
            sys.executable,
            "-m",
            "pip",
            "download",
            "--disable-pip-version-check",
            "--only-binary=:all:",
            "--no-deps",
            "--python-version",
            "3.12",
            "--implementation",
            "cp",
            "--abi",
            "cp312",
            "--abi",
            "abi3",
            "--abi",
            "none",
            "--dest",
            str(args.wheelhouse),
            "-r",
            str(path),
        ]
        for platform in TARGETS[args.target]:
            command.extend(["--platform", platform])
        subprocess.run(command, check=True)
    packages = inspect_wheels(args.wheelhouse, pins, args.target)
    value = {
        "schema_version": "idsov-wheel-lock-v1",
        "target": args.target,
        "python": "3.12.12",
        "pins_sha256": sha(path),
        "packages": packages,
    }
    args.output.write_text(
        json.dumps(value, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Locked {len(packages)} wheels for {args.target}")


if __name__ == "__main__":
    main()
