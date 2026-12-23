"""Operator checks must not turn readiness into approval or mutate assets."""

import json
import shutil
from pathlib import Path

import pytest

from toolkit.cli import main
from toolkit.readiness import diagnostic, preflight
from toolkit.runner import runtime_lock

ROOT = Path(__file__).resolve().parents[1]


def test_preflight_read_only_and_explicit(tmp_path, monkeypatch):
    monkeypatch.setenv("IDSOV_CONFIG", str(tmp_path/"real-nation.yaml"))
    target = tmp_path/"new-exercise"
    denied = preflight(tmp_path/"missing", workspace=target)
    assert not denied["ready"]
    assert len(denied["checks"]) == 1
    report = preflight(ROOT, simulate=True, workspace=target)
    assert report["ready"]
    assert not report["authorization_granted"]
    assert not report["network_isolation_verified"]
    assert report["independent_human_review"] == "not_performed"
    assert not list(tmp_path.iterdir())


def test_workspace_and_lock_failures_are_actionable(tmp_path):
    lock = tmp_path/"runtime.json"
    data = runtime_lock()
    data["python"] = "0.0.0"
    lock.write_text(json.dumps(data))
    report = preflight(ROOT, simulate=True, workspace=tmp_path, lock=lock)
    failures = {item["code"]: item for item in report["checks"] if not item["passed"]}
    assert set(failures) == {"WORKFLOW_RUNTIME", "NEW_WORKSPACE"}
    assert all(item["remedy"] for item in failures.values())
    data = runtime_lock()
    lock.write_text(json.dumps(data))
    assert preflight(ROOT, simulate=True, lock=lock)["ready"]


@pytest.mark.parametrize("change", ["fixture", "yaml", "missing", "inventory"])
def test_changed_assets_block_guided_execution(tmp_path, change, capsys):
    assets = tmp_path/"assets"
    for directory in ("config", "examples", "locks"):
        shutil.copytree(ROOT / directory, assets / directory)
    if change == "fixture":
        (assets /"examples/data/synthetic_pdsi.csv").write_text("real data")
    elif change == "yaml":
        (assets /"config/teaching_example.yaml").write_text("[")
    elif change == "missing":
        (assets /"locks/demo-assets.json").unlink()
    else:
        path = assets/"locks/demo-assets.json"
        inventory = json.loads(path.read_text())
        inventory["members"] = []
        path.write_text(json.dumps(inventory))
    workspace = tmp_path/"exercise"
    assert (
        main(
            [
                "guided-demo",
                "--assets-root",
                str(assets),
                "--workspace",
                str(workspace),
                "--simulate",
            ]
        )
        == 2
    )
    assert not workspace.exists()
    assert not json.loads(capsys.readouterr().out)["ready"]


def test_guided_cli_preserves_governance_checks(tmp_path, capsys):
    workspace = tmp_path/"exercise"
    args = ["guided-demo", "--assets-root", str(ROOT), "--workspace", str(workspace)]
    assert main(args) == 2
    assert not workspace.exists()
    capsys.readouterr()
    assert main(args + ["--simulate"]) == 0
    output = capsys.readouterr()
    report = json.loads(output.out)
    assert all(report["checks"].values())
    assert report["simulation"] is True
    assert report["independent_human_review"] == "not_performed"
    for step in (
        "EXPORT_BLOCKED",
        "TAMPER_REJECTED",
        "REVOCATION_ENFORCED",
        "COMPLETE",
    ):
        assert f"[{step}]" in output.err
    assert main(args + ["--simulate"]) == 2
    assert (workspace/"demo-report.json").exists()


@pytest.mark.parametrize(
    "reason,code",
    [
        ("AUTHORIZATION_EXPIRED", "AUTHORITY_NOT_CURRENT"),
        ("AUTHORIZATION_SUPERSEDED", "AUTHORITY_NOT_CURRENT"),
        ("UNRECORDED_AUTHORIZATION", "AUTHORIZATION_NOT_RECORDED"),
    ],
)
def test_diagnostics_preserve_original_reason(reason, code):
    message = diagnostic(ValueError(reason))
    assert reason in message and code in message and "steward" in message


def test_missing_path_cli_diagnostic(capsys):
    assert main(["inspect-run", "--run", str(ROOT/"does-not-exist")]) == 2
    assert "LOCAL_FILE_MISSING" in capsys.readouterr().err


def test_missing_dependency_blocks_preflight(monkeypatch):
    from toolkit import readiness

    lock = runtime_lock()
    lock["packages"]["pandas"] = None
    monkeypatch.setattr(readiness, "runtime_lock", lambda: lock)
    report = preflight(ROOT, simulate=True)
    assert not report["ready"]
    failure = next(item for item in report["checks"] if not item["passed"])
    assert failure["code"] == "WORKFLOW_RUNTIME"
