"""Fetch the existing reviewed wheel lock; never re-resolve or refresh it."""

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

if __package__:
    from .lock_offline_dependencies import TARGETS, inspect_wheels
else:
    from lock_offline_dependencies import TARGETS, inspect_wheels
if __package__:
    from .offline_common import read_json, sha
else:
    from offline_common import read_json, sha
from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", required=True, type=Path)
    parser.add_argument("--wheelhouse", required=True, type=Path)
    parser.add_argument(
        "--pins",
        type=Path,
        help="Explicit packaging pins; defaults to the platform lock pins",
    )
    args = parser.parse_args()
    lock = read_json(args.lock)
    target = lock["target"]
    pins_path = args.pins or ROOT / "locks" / f"cp312-{target}.pins"
    if sha(pins_path) != lock["pins_sha256"]:
        raise ValueError("Pins changed after lock review")
    args.wheelhouse.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="idsov-fetch-", dir=args.wheelhouse.parent
    ) as work:
        requirements = Path(work)/"requirements.txt"
        requirements.write_text(
            "\n".join(
                f"{p['name']}=={p['version']} --hash=sha256:{p['sha256']}"
                for p in lock["packages"]
            )
            + "\n"
        )
        command = [
            sys.executable,
            "-m",
            "pip",
            "download",
            "--disable-pip-version-check",
            "--only-binary=:all:",
            "--no-deps",
            "--require-hashes",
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
            str(requirements),
        ]
        for platform in TARGETS[target]:
            command.extend(["--platform", platform])
        subprocess.run(command, check=True)
    pins = [
        Requirement(line)
        for line in pins_path.read_text().splitlines()
        if line and not line.startswith("#")
    ]
    if inspect_wheels(args.wheelhouse, pins, target) != lock["packages"]:
        raise ValueError("Fetched wheels differ from reviewed lock")
    print(f"Verified {len(lock['packages'])} locked wheels")


if __name__ == "__main__":
    main()
