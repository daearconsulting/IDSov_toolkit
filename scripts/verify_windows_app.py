"""Local relocation/provenance tests; clean offline acceptance uses the PS harness."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from toolkit.windows_runtime import sha, verify_app


def verify(app, work):
    app, work = Path(app).resolve(strict=True), Path(work).absolute()
    manifest = verify_app(app)
    work.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ)
    env.update(
        PYTHONHOME=str(work/"absent-python"),
        PYTHONPATH=str(work/"absent-packages"),
        IDSOV_CONFIG=str(work/"not-a-nation.yaml"),
        PATH=str(Path(os.environ["SystemRoot"]) /"System32"),
    )
    results = []
    for index, name in enumerate(("First copy \u00e9", "Second copy \u57ce")):
        copy = work/name
        shutil.copytree(app, copy)
        verify_app(copy)
        executable = copy/"idsov-engine.exe"

        def run(args, success=True):
            started = time.perf_counter()
            process = subprocess.run(
                [str(executable), *map(str, args)],
                cwd=work,
                env=env,
                text=True,
                encoding="utf-8",
                errors="replace",
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=300,
            )
            (work/f"{index}-{args[0]}.log").write_text(
                process.stderr, encoding="utf-8"
            )
            if (process.returncode == 0) != success:
                raise ValueError(f"Packaged {args[0]} failed: {process.stderr}")
            return process, time.perf_counter() - started

        info, cold = run(["runtime-info"])
        runtime = json.loads(info.stdout)
        if not runtime["frozen"] or runtime["python"] != "3.12.12":
            raise ValueError("Wrong packaged runtime")
        if not (copy/runtime["python_dll"]).is_relative_to(copy):
            raise ValueError("External Python DLL")
        denied = work/f"denied-{index}"
        run(["guided-demo", "--workspace", denied], success=False)
        if denied.exists():
            raise ValueError("Missing simulation consent created outputs")
        output, elapsed = run(
            ["proof", "--workspace", work/f"exercise-{index}", "--simulate"]
        )
        proof = json.loads(output.stdout)
        if (
            proof["status"] != "passed"
            or not all(proof["checks"].values())
            or proof["independent_human_review"] != "not_performed"
        ):
            raise ValueError("Packaged proof failed")
        results.append(
            {
                "runtime": runtime,
                "cold_runtime_info_seconds": cold,
                "proof_seconds": elapsed,
                "proof": proof,
            }
        )
        if index == 1:
            fixture = copy/"demo/examples/data/synthetic_pdsi.csv"
            fixture.write_bytes(fixture.read_bytes() + b"tampered")
            tamper = work/"tamper-denied"
            run(["proof", "--workspace", tamper, "--simulate"], success=False)
            if tamper.exists():
                raise ValueError("Tampered application produced evidence")
    report = {
        "schema_version": "idsov-windows-local-verification-v1",
        "status": "passed",
        "manifest_sha256": sha(app/"app-manifest.json"),
        "source": manifest["source"],
        "locations": results,
        "checks": {
            "relocated_twice": True,
            "spaces_and_unicode": True,
            "host_python_variables_ignored": True,
            "simulation_required": True,
            "changed_teaching_asset_rejected": True,
        },
        "standard_user_observed": all(
            r["runtime"]["token"]["standard_user"] for r in results
        ),
        "clean_machine_verified": False,
        "os_network_isolation_verified": False,
        "clean_standard_user_offline_acceptance": "not_performed",
        "independent_human_review": "not_performed",
    }
    (work / "verification-report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", required=True, type=Path)
    parser.add_argument("--work", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.app, args.work)))
