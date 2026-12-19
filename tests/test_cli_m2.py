"""CLI decision intake and explicit revocation, without export."""

import json

from test_release import completed as completed
from test_runner import settings as settings

from toolkit.cli import main
from toolkit.runner import _json, _write


def args(settings):
    return [
        "--config",
        str(settings["config_path"]),
        "--policy",
        str(settings["policy_path"]),
        "--registry",
        str(settings["registry_path"]),
        "--simulate",
    ]


def test_cli_registry_initialization(tmp_path, capsys):
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    flags = [
        "--config",
        str(root / "config/teaching_example.yaml"),
        "--policy",
        str(root / "config/policies/teaching_river.yaml"),
        "--registry",
        str(tmp_path / "authority"),
        "--simulate",
        "--definition",
        str(root / "config/registries/teaching_river.json"),
    ]
    assert main(["init-registry", *flags]) == 0
    capsys.readouterr()
    assert main(["init-registry", *flags]) == 2
    assert "idsov:" in capsys.readouterr().err


def test_cli_record_check_inspect_revoke(completed, settings, tmp_path, capsys):
    metadata = tmp_path / "metadata.json"
    _write(metadata, {"title": "Synthetic classroom demonstration"})
    request = tmp_path / "request.json"
    flags = args(settings)
    assert (
        main(
            [
                "request-release",
                *flags,
                "--run",
                str(completed[0]),
                "--artifact",
                "annual",
                "--recipient",
                "fictional_classroom_partner",
                "--purpose",
                "classroom_drought_summary",
                "--metadata",
                str(metadata),
                "--output",
                str(request),
            ]
        )
        == 0
    )
    response = json.loads(capsys.readouterr().out)
    auth = _json(completed[0] / "authorization.json")
    auth.update(
        authorization_id="release-cli",
        action="release",
        supersedes=None,
        scope_digest=response["scope_digest"],
    )
    decision = tmp_path / "release.json"
    _write(decision, auth)
    context = [
        *flags,
        "--request",
        str(request),
        "--run",
        str(completed[0]),
        "--decision",
        str(decision),
    ]
    assert main(["record-decision", *context]) == 0
    capsys.readouterr()
    assert main(["check-decision", *context]) == 0
    assert json.loads(capsys.readouterr().out)["outcome"] == "allow"
    assert main(["inspect-decision", *flags, "--id", "release-cli"]) == 0
    assert (
        json.loads(capsys.readouterr().out)["record"]["authorization_id"]
        == "release-cli"
    )
    revoke = tmp_path / "revoke.json"
    auth.update(
        authorization_id="revoke-cli",
        decision="revoked",
        supersedes="release-cli",
        expires_utc=None,
    )
    _write(revoke, auth)
    assert (
        main(
            [
                "record-decision",
                *flags,
                "--request",
                str(request),
                "--run",
                str(completed[0]),
                "--decision",
                str(revoke),
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert main(["check-decision", *context]) == 2
    assert json.loads(capsys.readouterr().out)["reason"] == "AUTHORIZATION_SUPERSEDED"
