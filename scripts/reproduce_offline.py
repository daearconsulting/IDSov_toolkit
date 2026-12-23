"""Reproduce a synthetic workflow via the installed package, outside its checkout."""

import argparse
import contextlib
import csv
import importlib
import importlib.metadata as metadata
import io
import json
import math
import sys
import zipfile
from pathlib import Path


def reproduce(assets, workspace):
    import toolkit
    from toolkit.cli import main as cli_main

    assets = Path(assets).resolve(strict=True)
    workspace = Path(workspace).absolute()
    if not Path(toolkit.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()):
        raise ValueError(
            "Independent reproduction must import the installed venv package"
        )
    for name in (
        "numpy",
        "pandas",
        "geopandas",
        "shapely",
        "scipy",
        "matplotlib",
        "openpyxl",
    ):
        importlib.import_module(name)
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        status = cli_main(
            [
                "guided-demo",
                "--assets-root",
                str(assets),
                "--workspace",
                str(workspace),
                "--simulate",
            ]
        )
    if status != 0:
        raise ValueError(f"Guided demonstration failed: {output.getvalue()}")
    report = json.loads(output.getvalue())
    directories = [Path(p) for p in report["run_directories"]]

    def rows(path):
        with path.open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))

    annual = rows(directories[0]/"results/annual.csv")
    expected = rows(assets/"examples/expected/drought_summary/annual.csv")
    if len(annual) != 43 or len(expected) != 43:
        raise AssertionError("Expected 43 complete annual rows")
    for actual, reference in zip(annual, expected, strict=True):
        for key in ("year", "drought_months", "extreme_months"):
            if actual[key] != reference[key]:
                raise AssertionError("Independent annual count/year mismatch")
        if not math.isclose(
            float(actual["mean_pdsi"]),
            float(reference["mean_pdsi"]),
            abs_tol=1e-10,
            rel_tol=1e-12,
        ):
            raise AssertionError("Independent PDSI reference mismatch")
    coverage = rows(directories[0]/"results/coverage.csv")
    if coverage != rows(assets/"examples/expected/drought_summary/coverage.csv"):
        raise AssertionError("Independent coverage reference mismatch")
    excluded = [int(row["year"]) for row in coverage if row["included"] == "False"]
    if excluded != [1992, 2024]:
        raise AssertionError("Incomplete years were not excluded")
    for name in ("monthly.csv", "annual.csv", "coverage.csv"):
        if (directories[0]/"results"/name).read_bytes() != (
            directories[1]/"results"/name
        ).read_bytes():
            raise AssertionError("Repeated local analysis changed CSV bytes")
    with zipfile.ZipFile(report["package"]) as archive:
        if set(archive.namelist()) != {
            "artifacts/annual.csv",
            "metadata.json",
            "manifest.json",
        }:
            raise AssertionError("Unexpected export package members")
        if (
            archive.read("artifacts/annual.csv")
            != (directories[0]/"results/annual.csv").read_bytes()
        ):
            raise AssertionError("Export changed analytical bytes")
        if not json.loads(archive.read("manifest.json"))["simulation"]:
            raise AssertionError("Teaching package lost simulation label")
    result = {
        "schema_version": "idsov-reproduction-report-v1",
        "status": "passed",
        "simulation": True,
        "independent_human_review": "not_performed",
        "checks": report["checks"]
        | {
            "independent_static_references": True,
            "repeat_csv_bytes": True,
            "exact_package_inventory": True,
            "guided_cli_with_preflight": True,
        },
        "native_imports": "passed",
        "complete_years": 43,
        "excluded_years": excluded,
        "package_sha256": report["package_sha256"],
        "toolkit_version": metadata.version("tribal-data-sovereignty-toolkit"),
        "python": sys.version.split()[0],
        "limits": [
            "No independent human review",
            "No governance certification",
            "OS network isolation is evaluated by the outer verifier",
        ],
    }
    (workspace / "reproduction-report.json").write_text(
        json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", required=True, type=Path)
    parser.add_argument("--workspace", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(reproduce(args.assets, args.workspace), sort_keys=True))
