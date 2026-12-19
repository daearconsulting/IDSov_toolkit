"""Execution gate, reproducibility, local snapshots and CLI integration."""

import json
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests
import yaml

from toolkit.authorization import (
    AuthorityRegistry,
    _database,
    execution_context,
    initialize_store,
    record_decision,
)
from toolkit.cli import main
from toolkit.contracts import Authorization, Policy, Run, digest, file_digest
from toolkit.runner import (
    RunFailed,
    _json,
    _write,
    prepare,
    run,
    runtime_lock,
)
from toolkit.workflows import REGISTRY

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def settings(tmp_path):
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    (inputs / "synthetic_pdsi.csv").write_bytes(
        (ROOT / "examples/data/synthetic_pdsi.csv").read_bytes()
    )
    config = tmp_path / "nation.yaml"
    config.write_bytes((ROOT / "config/teaching_example.yaml").read_bytes())
    lock = tmp_path / "lock.json"
    _write(lock, runtime_lock())
    workflow = tmp_path / "workflow.yaml"
    workflow.write_bytes(
        (ROOT / "examples/workflows/drought_summary.yaml").read_bytes()
    )
    policy = tmp_path / "policy.yaml"
    policy.write_bytes((ROOT / "config/policies/teaching_river.yaml").read_bytes())
    registry = tmp_path / "registry"
    definition = AuthorityRegistry.from_dict(
        _json(ROOT / "config/registries/teaching_river.json")
    )
    initialize_store(registry, definition)
    return dict(
        registry_path=registry,
        workflow_path=workflow,
        config_path=config,
        policy_path=policy,
        input_root=inputs,
        lock_path=lock,
        purpose="classroom_drought_summary",
        classification="PUBLIC",
        simulate=True,
    )


def approval(settings, **changes):
    now = datetime.now(timezone.utc)
    data = dict(
        schema_version="idsov-lifecycle-v1",
        authorization_id="fictional-" + __import__("uuid").uuid4().hex,
        action="execute",
        issuer="fictional_river_steward",
        role="fictional_data_steward",
        registry_reference="simulation:teaching_river",
        evidence_reference="fictional:classroom-review",
        decision="approved",
        scope_digest=digest(prepare(**settings).scope),
        issued_utc=(now - timedelta(minutes=1)).isoformat(),
        expires_utc=(now + timedelta(hours=1)).isoformat(),
        supersedes=None,
        simulation=True,
    )
    auth = Authorization.from_dict(dict(data, **changes))
    if not changes:
        policy = Policy.load(
            settings["policy_path"], config_path=settings["config_path"]
        )
        with _database(settings["registry_path"]) as db:
            row = db.execute(
                "SELECT id FROM decisions WHERE scope=? AND id NOT IN "
                "(SELECT predecessor FROM decisions WHERE predecessor IS NOT NULL)",
                (auth.scope_digest,),
            ).fetchone()
        if row:
            data["supersedes"] = row[0]
            auth = Authorization.from_dict(data)
        record_decision(
            settings["registry_path"],
            policy,
            execution_context(prepare(**settings).scope),
            auth,
            simulate=True,
        )
    return auth


def test_local_reproducibility_and_manifest(settings, tmp_path, monkeypatch):
    def no_network(*args, **kwargs):
        raise AssertionError("No network permitted")

    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(requests.sessions.Session, "request", no_network)
    auth = approval(settings)
    paths = [
        run(workspace=tmp_path / "runs", authorization=auth, **settings)
        for _ in range(2)
    ]
    assert paths[0] != paths[1]
    for name in ("monthly.csv", "annual.csv", "coverage.csv"):
        assert (paths[0] / "results" / name).read_bytes() == (
            paths[1] / "results" / name
        ).read_bytes()
    record = Run.from_dict(_json(paths[0] / "run.json"))
    assert record.status == "completed" and record.synthetic and record.simulation
    assert record.environment_digest == file_digest(settings["lock_path"])
    assert record.code_digest == _json(paths[0] / "code_identity.json")["source_digest"]
    assert {a.artifact_id for a in record.artifacts} == {
        "monthly",
        "annual",
        "coverage",
    }
    for artifact in record.artifacts:
        assert artifact.release_state == "pending" and artifact.parents == ["input"]
        assert artifact.sha256 == file_digest(paths[0] / artifact.private_path)
    assert (
        file_digest(paths[0] / "inputs/observations.csv")
        == record.input_digests["input"]
    )
    assert _json(paths[0] / "code_identity.json")["commit"]


@pytest.mark.parametrize(
    "change",
    [
        {"scope_digest": "0" * 64},
        {"action": "release"},
        {"decision": "denied"},
        {"decision": "requires_review"},
        {"decision": "revoked"},
        {"simulation": False},
        {"issuer": "analyst"},
        {"role": "analyst"},
        {"registry_reference": "real"},
        {"supersedes": "older-decision"},
        {"issued_utc": "2099-01-01T00:00:00Z", "expires_utc": None},
        {"issued_utc": "2000-01-01T00:00:00Z", "expires_utc": "2001-01-01T00:00:00Z"},
    ],
)
def test_execution_denied_before_output_creation(settings, tmp_path, change):
    workspace = tmp_path / "runs"
    with pytest.raises(ValueError):
        run(workspace=workspace, authorization=approval(settings, **change), **settings)
    assert not workspace.exists()


def test_missing_authorization_and_operational_mode(settings, tmp_path):
    workspace = tmp_path / "runs"
    with pytest.raises(ValueError, match="authorization"):
        run(workspace=workspace, **settings)
    with pytest.raises(ValueError, match="simulation-only"):
        run(workspace=workspace, **dict(settings, simulate=False))
    assert not workspace.exists()


@pytest.mark.parametrize("change", ["input", "parameters", "policy", "code", "lock"])
def test_changed_scope_requires_new_approval(settings, tmp_path, monkeypatch, change):
    auth = approval(settings)
    if change == "input":
        with (settings["input_root"] / "synthetic_pdsi.csv").open("ab") as f:
            f.write(b"\n")
    elif change == "parameters":
        value = yaml.safe_load(Path(settings["workflow_path"]).read_text("utf-8-sig"))
        value["parameters"]["divisions"] = [7]
        path = tmp_path / "workflow.yaml"
        path.write_text(yaml.safe_dump(value))
        settings["workflow_path"] = path
    elif change == "policy":
        value = yaml.safe_load(Path(settings["policy_path"]).read_text())
        value["version"] = "2"
        path = tmp_path / "policy.yaml"
        path.write_text(yaml.safe_dump(value))
        settings["policy_path"] = path
    elif change == "code":
        from toolkit import runner

        old = runner.code_identity
        monkeypatch.setattr(
            runner, "code_identity", lambda: dict(old(), source_digest="b" * 64)
        )
    else:
        value = _json(settings["lock_path"])
        value["packages"]["pandas"] = "0"
        _write(settings["lock_path"], value)
    with pytest.raises(ValueError):
        run(workspace=tmp_path / "runs", authorization=auth, **settings)
    assert not (tmp_path / "runs").exists()


@pytest.mark.parametrize(
    "failure",
    ["raise", "input", "snapshot", "inventory", "config", "workflow", "policy", "lock"],
)
def test_failure_is_finalized_and_rerun_uses_new_directory(
    settings, tmp_path, monkeypatch, failure
):
    auth = approval(settings)
    original = REGISTRY["drought_summary_v1"]

    def broken(input_path, output_dir, workflow):
        if failure == "raise":
            raise ValueError("Deliberate failure")
        original(input_path, output_dir, workflow)
        if failure == "input":
            with (settings["input_root"] / "synthetic_pdsi.csv").open("ab") as f:
                f.write(b"\n")
        elif failure == "snapshot":
            input_path.write_bytes(b"changed")
        elif failure == "inventory":
            (output_dir / "extra.csv").write_text("not declared")
        elif failure in {"policy", "workflow"}:
            path = settings[f"{failure}_path"]
            data = yaml.safe_load(path.read_text("utf-8-sig"))
            if failure == "policy":
                data["version"] = "2"
            else:
                data["parameters"]["divisions"] = [7]
            path.write_text(yaml.safe_dump(data))
        elif failure == "lock":
            with settings["lock_path"].open("ab") as f:
                f.write(b"\n")
        else:
            with settings["config_path"].open("ab") as f:
                f.write(b"\n")

    monkeypatch.setitem(REGISTRY, "drought_summary_v1", broken)
    with pytest.raises(RunFailed) as raised:
        run(workspace=tmp_path / "runs", authorization=auth, **settings)
    directory = raised.value.run_dir
    record = Run.from_dict(_json(directory / "run.json"))
    assert record.status == "failed" and record.artifacts == []
    assert (directory / "failure.json").exists()
    # Restore local files; the failed directory must never be reused.
    settings["config_path"].write_bytes(
        (ROOT / "config/teaching_example.yaml").read_bytes()
    )
    (settings["input_root"] / "synthetic_pdsi.csv").write_bytes(
        (ROOT / "examples/data/synthetic_pdsi.csv").read_bytes()
    )
    settings["policy_path"].write_bytes(
        (ROOT / "config/policies/teaching_river.yaml").read_bytes()
    )
    settings["workflow_path"].write_bytes(
        (ROOT / "examples/workflows/drought_summary.yaml").read_bytes()
    )
    _write(settings["lock_path"], runtime_lock())
    monkeypatch.setitem(REGISTRY, "drought_summary_v1", original)
    new = run(workspace=tmp_path / "runs", authorization=approval(settings), **settings)
    assert new != directory and _json(directory / "run.json")["status"] == "failed"


def test_unreviewed_entrypoint_and_unsupported_parameters(settings, tmp_path):
    source = yaml.safe_load(Path(settings["workflow_path"]).read_text("utf-8-sig"))
    for key, value in [
        ("entry_point", "os.system"),
        ("parameters", {"divisions": [8, 7]}),
        ("parameters", {"divisions": [True]}),
        ("parameters", {"divisions": [7, 8], "threshold": -1}),
    ]:
        path = tmp_path / "workflow.yaml"
        path.write_text(yaml.safe_dump(dict(source, **{key: value})))
        with pytest.raises(ValueError):
            prepare(**dict(settings, workflow_path=path))


def cli_args(settings):
    flags = {
        "workflow": "workflow_path",
        "config": "config_path",
        "policy": "policy_path",
        "input-root": "input_root",
        "lock": "lock_path",
        "purpose": "purpose",
        "classification": "classification",
        "registry": "registry_path",
    }
    args = []
    for flag, key in flags.items():
        args.extend([f"--{flag}", str(settings[key])])
    return [*args, "--simulate"]


def test_cli_validate_scope_run_and_inspect(settings, tmp_path, capsys):
    flags = cli_args(settings)
    assert main(["validate", *flags]) == 0
    assert json.loads(capsys.readouterr().out)["scope"]["simulation"]
    scope_path = tmp_path / "scope.json"
    assert main(["execution-scope", *flags, "--output", str(scope_path)]) == 0
    capsys.readouterr()
    assert _json(scope_path)["scope_digest"] == digest(prepare(**settings).scope)
    auth_path = tmp_path / "execution.json"
    _write(auth_path, approval(settings).to_dict())
    workspace = tmp_path / "runs"
    assert (
        main(
            [
                "run",
                *flags,
                "--authorization",
                str(auth_path),
                "--workspace",
                str(workspace),
            ]
        )
        == 0
    )
    directory = json.loads(capsys.readouterr().out)["run_dir"]
    assert main(["inspect-run", "--run", directory]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "completed"
    assert (
        main(
            [
                "run",
                *flags,
                "--authorization",
                str(tmp_path / "missing"),
                "--workspace",
                str(tmp_path / "denied"),
            ]
        )
        == 2
    )
    assert not (tmp_path / "denied").exists()
    assert "idsov:" in capsys.readouterr().err


def test_arbitrary_csv_cannot_be_mislabelled_synthetic(settings):
    (settings["input_root"] / "synthetic_pdsi.csv").write_text(
        "date,division,pdsi\n2000-01-01,7,0\n"
    )
    with pytest.raises(ValueError, match="bundled synthetic"):
        prepare(**settings)


def test_cli_error_for_bad_yaml(settings, tmp_path, capsys):
    path = tmp_path / "malformed.yaml"
    path.write_text("[not: valid")
    assert main(["validate", *cli_args(dict(settings, workflow_path=path))]) == 2
    assert "idsov:" in capsys.readouterr().err


def test_environment_lock_cli_is_explicit_and_does_not_overwrite(tmp_path, capsys):
    path = tmp_path / "lock.json"
    assert main(["environment-lock", "--output", str(path)]) == 0
    capsys.readouterr()
    assert _json(path) == runtime_lock()
    assert main(["environment-lock", "--output", str(path)]) == 2
    assert "overwrite" in capsys.readouterr().err


def test_input_symlink_cannot_escape_explicit_root(settings, tmp_path):
    outside = tmp_path / "outside.csv"
    path = settings["input_root"] / "synthetic_pdsi.csv"
    outside.write_bytes(path.read_bytes())
    path.unlink()
    try:
        path.symlink_to(outside)
    except OSError:
        pytest.skip("Symlinks unavailable in this Windows environment")
    with pytest.raises(ValueError, match="within input-root"):
        prepare(**settings)


def test_execution_revoked_during_analysis_fails_run(settings, tmp_path, monkeypatch):
    from toolkit.authorization import execution_context, record_decision

    auth = approval(settings)
    original = REGISTRY["drought_summary_v1"]

    def revoke_during_run(input_path, output_dir, workflow):
        original(input_path, output_dir, workflow)
        data = auth.to_dict()
        data.update(
            authorization_id="revoke-during-run",
            decision="revoked",
            supersedes=auth.authorization_id,
            expires_utc=None,
        )
        policy = Policy.load(
            settings["policy_path"], config_path=settings["config_path"]
        )
        record_decision(
            settings["registry_path"],
            policy,
            execution_context(prepare(**settings).scope),
            Authorization.from_dict(data),
            simulate=True,
        )

    monkeypatch.setitem(REGISTRY, "drought_summary_v1", revoke_during_run)
    with pytest.raises(RunFailed) as raised:
        run(workspace=tmp_path / "runs", authorization=auth, **settings)
    assert _json(raised.value.run_dir / "run.json")["status"] == "failed"
    assert "SUPERSEDED" in _json(raised.value.run_dir / "failure.json")["message"]
