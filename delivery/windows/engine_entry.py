"""W1 teaching-only frozen entry point; W2 desktop interface is separate."""

import argparse
import csv
import json
import math
import os
import sys
import time
import uuid
from pathlib import Path

from toolkit.windows_runtime import runtime_evidence, verify_app


def proof(root, workspace):
    from toolkit.contracts import Run
    from toolkit.demo import run_demo
    from toolkit.readiness import preflight

    workspace = Path(workspace).absolute()
    if workspace.resolve().is_relative_to(root):
        raise ValueError("Keep exercise evidence outside the application directory")
    readiness = preflight(root / "demo", simulate=True, workspace=workspace)
    if not readiness["ready"]:
        raise ValueError(f"Preflight failed: {readiness['checks']}")
    started = time.perf_counter()
    report = run_demo(
        root/"demo",
        workspace,
        progress=lambda code, text: print(f"[{code}] {text}", file=sys.stderr),
    )
    runs = [Path(p) for p in report["run_directories"]]
    for run in runs:
        record = Run.from_dict(json.loads((run / "run.json").read_text()))
        if record.status != "completed" or any(
            a.release_state != "pending" for a in record.artifacts
        ):
            raise ValueError("Teaching artifact state changed")
        identity = json.loads((run/"code_identity.json").read_text())
        if identity["kind"] != "frozen_directory" or not identity["sources"]:
            raise ValueError("Missing frozen build provenance")
    for name in ("monthly.csv", "annual.csv", "coverage.csv"):
        if (runs[0] /"results"/name).read_bytes() != (
            runs[1] /"results"/name
        ).read_bytes():
            raise ValueError("Repeated analysis bytes differ")

    def rows(path):
        with path.open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))

    expected = root/"demo/examples/expected/drought_summary"
    actual = rows(runs[0] /"results/annual.csv")
    reference = rows(expected / "annual.csv")
    if len(actual) != 43 or len(reference) != 43:
        raise ValueError("Independent annual row-count mismatch")
    for left, right in zip(actual, reference, strict=True):
        for key in right:
            equal = (
                math.isclose(
                    float(left[key]), float(right[key]), abs_tol=1e-10, rel_tol=1e-12
                )
                if key == "mean_pdsi"
                else left[key] == right[key]
            )
            if not equal:
                raise ValueError("Independent scientific reference mismatch")
    if rows(runs[0] / "results/coverage.csv") != rows(expected / "coverage.csv"):
        raise ValueError("Independent coverage mismatch")
    result = {
        "schema_version": "idsov-windows-proof-v1",
        "status": "passed",
        "simulation": True,
        "independent_human_review": "not_performed",
        "runtime": runtime_evidence(),
        "demo": report,
        "checks": {
            "independent_static_references": True,
            "repeat_csv_bytes": True,
            "pending_artifacts": True,
            "frozen_build_provenance": True,
        },
        "exercise_seconds": time.perf_counter() - started,
    }
    (workspace/"windows-proof.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="IDSov fictional teaching engine")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("runtime-info")
    commands.add_parser("start-teaching")
    for name in ("preflight", "guided-demo", "proof"):
        command = commands.add_parser(name)
        command.add_argument("--simulate", action="store_true", required=True)
        command.add_argument("--workspace", type=Path, required=name != "preflight")
    args = parser.parse_args(argv)
    root = Path(sys.executable).resolve().parent
    try:
        verify_app(root)
        if args.command == "runtime-info":
            result = runtime_evidence()
        elif args.command == "start-teaching":
            print(
                "Fictional data and approvals only. "
                "Independent human review is pending."
            )
            if (
                input("Type SIMULATE to run the teaching proof, or close to stop: ")
                != "SIMULATE"
            ):
                return 2
            parent = Path(os.environ["LOCALAPPDATA"])/"IDSov/Exercises"
            parent.mkdir(parents=True, exist_ok=True)
            result = proof(root, parent / ("exercise-" + uuid.uuid4().hex))
        elif args.command == "proof":
            result = proof(root, args.workspace)
        else:
            from toolkit.cli import main as cli_main

            flags = [args.command, "--assets-root", str(root/"demo"), "--simulate"]
            if args.workspace is not None:
                flags += ["--workspace", str(args.workspace)]
            return cli_main(flags)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (ValueError, OSError, TypeError, KeyError) as error:
        print(
            f"idsov: {error}\nKeep existing evidence and ask the local helper.",
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
