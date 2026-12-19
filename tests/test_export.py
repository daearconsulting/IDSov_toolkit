"""M3 exact snapshots, policy rechecks, revocation and hostile package tests."""

import copy
import hashlib
import json
import stat
import threading
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from test_release import completed as completed
from test_release import make_review
from test_runner import settings as settings

from toolkit import authorization as authority
from toolkit import export as module
from toolkit.authorization import (
    AuthorityRegistry,
    record_decision,
    update_registry,
)
from toolkit.cli import main
from toolkit.contracts import (
    SCHEMA_VERSION,
    Authorization,
    ExportManifest,
    ReleaseRequest,
    canonical_json,
    file_digest,
)
from toolkit.export import export_package, verify_package
from toolkit.release import ReleaseReview, release_context
from toolkit.runner import _json, _write


@pytest.fixture
def released(completed, settings, tmp_path):
    review = make_review(completed, settings, tmp_path)
    context = release_context(
        review,
        completed[0],
        completed[1],
        registry_path=settings["registry_path"],
        simulate=True,
    )
    data = _json(completed[0] / "authorization.json")
    data.update(
        authorization_id="approved-release",
        action="release",
        scope_digest=review.content_digest,
        supersedes=None,
    )
    auth = Authorization.from_dict(data)
    record_decision(
        settings["registry_path"], completed[1], context, auth, simulate=True
    )
    decision = tmp_path / "decision.json"
    _write(decision, auth.to_dict())
    destination = tmp_path / "published"
    destination.mkdir()
    args = dict(
        run_dir=completed[0],
        request_path=tmp_path / "request.json",
        authorization_path=decision,
        config_path=settings["config_path"],
        policy_path=settings["policy_path"],
        registry_path=settings["registry_path"],
        destination=destination / "release.zip",
        simulate=True,
    )
    return args, review, auth, completed[1], context


def revoke(released):
    args, _, auth, policy, context = released
    data = auth.to_dict()
    data.update(
        authorization_id="revoked-release",
        decision="revoked",
        supersedes=auth.authorization_id,
        expires_utc=None,
    )
    record_decision(
        args["registry_path"],
        policy,
        context,
        Authorization.from_dict(data),
        simulate=True,
    )


def assert_no_deliverable(args):
    assert not Path(args["destination"]).exists()
    assert not list(Path(args["destination"]).parent.glob(".idsov-export-*"))


def test_exact_allowlisted_package_and_no_private_provenance(released):
    args, review, _, _, _ = released
    result = export_package(**args)
    assert result["simulation"] and result["release_reference"].startswith("SIMULATED-")
    package = Path(args["destination"])
    with zipfile.ZipFile(package) as archive:
        assert set(archive.namelist()) == {
            "artifacts/annual.csv",
            "metadata.json",
            "manifest.json",
        }
        assert (
            archive.read("artifacts/annual.csv")
            == (args["run_dir"] / "results/annual.csv").read_bytes()
        )
        assert (
            archive.read("metadata.json")
            == (canonical_json(review.request.metadata) + "\n").encode()
        )
        manifest = json.loads(archive.read("manifest.json"))
        assert (
            manifest["simulation"]
            and manifest["request_digest"] == review.content_digest
        )
        assert (
            "approval_reviewer" not in manifest and "evidence_reference" not in manifest
        )
        assert "private_path" not in manifest and "recipients" not in manifest
    verified = verify_package(
        package, expected_review=review, expected_sha256=result["sha256"], simulate=True
    )
    assert verified["integrity"] == "valid" and verified["request_bound"]
    assert (
        not verified["issuer_authenticated"] and not verified["authorization_current"]
    )
    assert all(
        a["release_state"] == "pending"
        for a in _json(args["run_dir"] / "run.json")["artifacts"]
    )
    assert not list(package.parent.glob(".idsov-export-*"))
    before = package.read_bytes()
    with pytest.raises(FileExistsError):
        export_package(**args)
    assert package.read_bytes() == before


@pytest.mark.parametrize(
    "target",
    ["artifact", "metadata", "request", "policy", "decision", "mode", "failed-run"],
)
def test_changed_content_or_approval_never_publishes(released, tmp_path, target):
    args, _, _, _, _ = released
    if target == "artifact":
        path = args["run_dir"] / "results/annual.csv"
        path.write_bytes(path.read_bytes() + b"\n")
    elif target == "metadata":
        metadata = tmp_path / "metadata.json"
        _write(metadata, {"title": "unapproved"})
        args["metadata_path"] = metadata
    elif target == "request":
        data = _json(args["request_path"])
        data["request"]["metadata"]["title"] = "changed"
        _write(args["request_path"], data)
    elif target == "policy":
        import yaml

        data = yaml.safe_load(args["policy_path"].read_text())
        data["version"] = "changed"
        args["policy_path"].write_text(yaml.safe_dump(data))
    elif target == "decision":
        data = _json(args["authorization_path"])
        data["evidence_reference"] = "fictional:altered"
        _write(args["authorization_path"], data)
    elif target == "mode":
        args["simulate"] = False
    else:
        data = _json(args["run_dir"] / "run.json")
        data["status"] = "failed"
        _write(args["run_dir"] / "run.json", data)
    with pytest.raises(ValueError):
        export_package(**args)
    assert_no_deliverable(args)


def test_unrecorded_approval_and_revoked_approval_are_denied(released):
    args, _, auth, _, _ = released
    data = auth.to_dict()
    data["authorization_id"] = "unrecorded"
    _write(args["authorization_path"], data)
    with pytest.raises(ValueError, match="UNRECORDED"):
        export_package(**args)
    _write(args["authorization_path"], auth.to_dict())
    revoke(released)
    with pytest.raises(ValueError, match="SUPERSEDED"):
        export_package(**args)
    assert_no_deliverable(args)


@pytest.mark.parametrize(
    "change",
    ["revocation", "expiry", "registry", "metadata", "staged-zip", "publication"],
)
def test_change_during_staging_is_rechecked_and_cleanup_is_complete(
    released, monkeypatch, change
):
    args, review, auth, policy, _ = released
    original = module._write_archive

    def changed(path, files):
        original(path, files)
        if change == "revocation":
            revoke(released)
        elif change == "expiry":

            class Later(datetime):
                @classmethod
                def now(cls, tz=None):
                    return datetime.fromisoformat(auth.expires_utc) + timedelta(
                        seconds=1
                    )

            monkeypatch.setattr(authority, "datetime", Later)
        elif change == "registry":
            definition = _json(args["registry_path"] / "registry.json")
            definition["grants"][0]["active"] = False
            update_registry(
                args["registry_path"],
                policy,
                AuthorityRegistry.from_dict(definition),
                simulate=True,
            )
        elif change == "metadata":
            data = _json(args["request_path"])
            data["request"]["metadata"]["title"] = "changed during staging"
            _write(args["request_path"], data)
        elif change == "staged-zip":
            with path.open("ab") as stream:
                stream.write(b"tampered")

    monkeypatch.setattr(module, "_write_archive", changed)
    if change == "publication":

        def denied(*args):
            raise OSError("Deliberate publication failure")

        monkeypatch.setattr(module, "_publish", denied)
    with pytest.raises((ValueError, OSError)):
        export_package(**args)
    assert_no_deliverable(args)


def test_expiry_after_staged_verification_is_checked_at_publication(
    released, monkeypatch
):
    args, _, auth, _, _ = released
    original = module.verify_package
    calls = []

    def late(*args, **kwargs):
        result = original(*args, **kwargs)
        calls.append(1)
        if len(calls) == 2:

            class Later(datetime):
                @classmethod
                def now(cls, tz=None):
                    return datetime.fromisoformat(auth.expires_utc) + timedelta(
                        seconds=1
                    )

            monkeypatch.setattr(authority, "datetime", Later)
        return result

    monkeypatch.setattr(module, "verify_package", late)
    with pytest.raises(ValueError, match="EXPIRED"):
        export_package(**args)
    assert_no_deliverable(args)


def test_concurrent_revocation_serializes_after_publication(released, monkeypatch):
    args, _, _, _, _ = released
    started = threading.Event()
    finished = threading.Event()
    errors = []
    original = module._publish
    thread = None

    def record():
        started.set()
        try:
            revoke(released)
        except Exception as error:
            errors.append(error)
        finally:
            finished.set()

    def publish(staged, destination):
        nonlocal thread
        thread = threading.Thread(target=record)
        thread.start()
        assert started.wait(2)
        assert not finished.wait(0.15), (
            "Revocation must wait for publication's transaction"
        )
        original(staged, destination)

    monkeypatch.setattr(module, "_publish", publish)
    export_package(**args)
    thread.join(timeout=10)
    assert finished.is_set() and not errors
    # The publication happened before revocation; subsequent exports are blocked.
    args["destination"] = Path(args["destination"]).with_name("blocked.zip")
    with pytest.raises(ValueError, match="SUPERSEDED"):
        export_package(**args)
    assert_no_deliverable(args)


def test_cli_export_and_offline_verification(released, capsys):
    args, _, _, _, _ = released
    flags = [
        "--run",
        str(args["run_dir"]),
        "--request",
        str(args["request_path"]),
        "--authorization",
        str(args["authorization_path"]),
        "--config",
        str(args["config_path"]),
        "--policy",
        str(args["policy_path"]),
        "--registry",
        str(args["registry_path"]),
        "--destination",
        str(args["destination"]),
        "--simulate",
    ]
    assert main(["export", *flags]) == 0
    result = json.loads(capsys.readouterr().out)
    assert (
        main(
            [
                "verify-package",
                str(args["destination"]),
                "--request",
                str(args["request_path"]),
                "--sha256",
                result["sha256"],
                "--simulate",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["request_bound"]
    assert main(["verify-package", str(args["destination"])]) == 2
    assert "MODE_MISMATCH" in capsys.readouterr().err


@pytest.fixture
def simple_package(tmp_path):
    data = b"year,mean_pdsi\n2000,-2\n"
    sha = hashlib.sha256(data).hexdigest()
    request = ReleaseRequest(
        SCHEMA_VERSION,
        "request",
        "run",
        {"annual": sha},
        {"title": "Synthetic"},
        ["fictional"],
        "teaching",
        [],
        "a" * 64,
        True,
    )
    review = ReleaseReview(SCHEMA_VERSION, request, "b" * 64)
    files = {
        "artifacts/annual.csv": data,
        "metadata.json": module._json_bytes(request.metadata),
    }
    manifest = ExportManifest(
        SCHEMA_VERSION,
        module._reference(review),
        review.content_digest,
        {key: hashlib.sha256(value).hexdigest() for key, value in files.items()},
        [],
        True,
    )
    files["manifest.json"] = module._json_bytes(manifest.to_dict())
    path = tmp_path / "package.zip"
    module._write_archive(path, files)
    return path, files, review


@pytest.mark.parametrize(
    "change",
    [
        "artifact",
        "metadata",
        "extra",
        "missing",
        "schema",
        "traversal",
        "absolute",
        "case-collision",
        "symlink",
        "compression",
        "duplicate",
        "noncanonical-json",
        "manifest-extra",
        "oversized",
        "trailing",
    ],
)
def test_hostile_or_tampered_packages_rejected(simple_package, monkeypatch, change):
    path, files, review = simple_package
    modified = dict(files)
    if change == "trailing":
        with path.open("ab") as stream:
            stream.write(b"trailing bytes")
    elif change == "artifact":
        modified["artifacts/annual.csv"] += b"tampered"
    elif change == "metadata":
        modified["metadata.json"] = b'{"title":"different"}\n'
    elif change in {"extra", "traversal", "absolute", "case-collision"}:
        name = {
            "extra": "private.json",
            "traversal": "../private.csv",
            "absolute": "/private.csv",
            "case-collision": "artifacts/ANNUAL.csv",
        }[change]
        modified[name] = b"private"
    elif change == "missing":
        del modified["artifacts/annual.csv"]
    elif change in {"schema", "manifest-extra"}:
        value = json.loads(modified["manifest.json"])
        value["schema_version" if change == "schema" else "unexpected"] = "unsupported"
        modified["manifest.json"] = module._json_bytes(value)
    elif change == "noncanonical-json":
        modified["metadata.json"] = b'{ "title": "Synthetic" }\n'
    elif change == "oversized":
        monkeypatch.setattr(module, "MAX_MEMBER", 1)
    if change in {"symlink", "compression", "duplicate"}:
        with zipfile.ZipFile(path, "w") as archive:
            for name, body in sorted(files.items()):
                info = zipfile.ZipInfo(name, date_time=module.FIXED_TIME)
                info.create_system = 3
                info.external_attr = (
                    stat.S_IFLNK if change == "symlink" else stat.S_IFREG | 0o600
                ) << 16
                info.compress_type = (
                    zipfile.ZIP_DEFLATED
                    if change == "compression"
                    else zipfile.ZIP_STORED
                )
                archive.writestr(info, body)
            if change == "duplicate":
                with pytest.warns(UserWarning):
                    archive.writestr("metadata.json", files["metadata.json"])
    elif change != "trailing":
        module._write_archive(path, modified)
    with pytest.raises(ValueError):
        verify_package(path, expected_review=review, simulate=True)


def test_offline_self_consistency_does_not_authenticate_rewritten_manifest(
    simple_package,
):
    path, files, review = simple_package
    result = verify_package(path, simulate=True)
    assert not result["request_bound"] and not result["issuer_authenticated"]
    trusted = file_digest(path)
    with pytest.raises(ValueError, match="MODE_MISMATCH"):
        verify_package(path)
    modified = copy.deepcopy(files)
    modified["artifacts/annual.csv"] = b"different data\n"
    manifest = json.loads(modified["manifest.json"])
    manifest["members"]["artifacts/annual.csv"] = hashlib.sha256(
        modified["artifacts/annual.csv"]
    ).hexdigest()
    modified["manifest.json"] = module._json_bytes(manifest)
    module._write_archive(path, modified)
    assert verify_package(path, simulate=True)["integrity"] == "valid"
    with pytest.raises(ValueError, match="REQUEST_MISMATCH"):
        verify_package(path, expected_review=review, simulate=True)
    with pytest.raises(ValueError, match="PACKAGE_DIGEST_MISMATCH"):
        verify_package(path, expected_sha256=trusted, simulate=True)


def test_tampering_after_first_verification_is_caught_before_publish(
    released, monkeypatch
):
    args, _, _, _, _ = released
    original = module.verify_package
    calls = []

    def verified_then_changed(path, **kwargs):
        result = original(path, **kwargs)
        calls.append(1)
        if len(calls) == 1:
            with Path(path).open("ab") as stream:
                stream.write(b"tamper after initial verification")
        return result

    monkeypatch.setattr(module, "verify_package", verified_then_changed)
    with pytest.raises(ValueError):
        export_package(**args)
    assert_no_deliverable(args)


def test_destination_created_during_staging_is_not_replaced(released, monkeypatch):
    args, _, _, _, _ = released
    original = module._write_archive

    def competing_publication(path, files):
        original(path, files)
        Path(args["destination"]).write_bytes(b"another writer's existing package")

    monkeypatch.setattr(module, "_write_archive", competing_publication)
    with pytest.raises(FileExistsError):
        export_package(**args)
    assert (
        Path(args["destination"]).read_bytes() == b"another writer's existing package"
    )
    assert not list(Path(args["destination"]).parent.glob(".idsov-export-*"))


def test_artifact_symlink_is_rejected(released, tmp_path):
    args, _, _, _, _ = released
    source = args["run_dir"] / "results/annual.csv"
    target = source.with_name("backup.csv")
    source.rename(target)
    try:
        source.symlink_to(target)
    except OSError:
        pytest.skip("Windows symlink creation unavailable")
    with pytest.raises(ValueError, match="SYMLINK"):
        export_package(**args)
    assert_no_deliverable(args)


def test_registry_update_cli_is_scoped_and_changes_current_authority(
    released, tmp_path, capsys
):
    args, _, _, _, _ = released
    definition = _json(args["registry_path"] / "registry.json")
    definition["grants"][0]["active"] = False
    path = tmp_path / "updated-registry.json"
    _write(path, definition)
    assert (
        main(
            [
                "update-registry",
                "--definition",
                str(path),
                "--registry",
                str(args["registry_path"]),
                "--policy",
                str(args["policy_path"]),
                "--config",
                str(args["config_path"]),
                "--simulate",
            ]
        )
        == 0
    )
    capsys.readouterr()
    with pytest.raises(ValueError, match="INACTIVE"):
        export_package(**args)
    assert_no_deliverable(args)


def test_staging_directory_is_private(tmp_path):
    with module._private_staging(tmp_path) as folder:
        assert folder.parent == tmp_path and folder.is_dir()
        if module.os.name == "nt":
            acls = authority._windows_acls([folder])
            assert all(
                rule["sid"] in {authority.principal(), "S-1-5-18"}
                for rule in acls[0]["rules"]
                if rule["allow"]
            )
        else:
            assert folder.stat().st_mode & 0o077 == 0
    assert not folder.exists()


def test_final_acl_inspection_precedes_fresh_expiry_check(released, monkeypatch):
    args, _, auth, _, _ = released
    original = authority.load_registry

    def delayed_inspection(*values, **kwargs):
        registry = original(*values, **kwargs)

        class Later(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime.fromisoformat(auth.expires_utc) + timedelta(seconds=1)

        # Simulate time crossing expiry during the final registry/ACL inspection.
        monkeypatch.setattr(authority, "datetime", Later)
        return registry

    initial = module.verify_package
    count = []

    def verified(*values, **kwargs):
        result = initial(*values, **kwargs)
        count.append(1)
        if len(count) == 2:
            monkeypatch.setattr(authority, "load_registry", delayed_inspection)
        return result

    monkeypatch.setattr(module, "verify_package", verified)
    with pytest.raises(ValueError, match="EXPIRED"):
        export_package(**args)
    assert_no_deliverable(args)


def test_parent_components_cannot_bypass_destination_separation(released):
    args, _, _, _, _ = released
    outside = args["run_dir"].parent / "outside"
    outside.mkdir()
    args["destination"] = outside / ".." / args["run_dir"].name / "inside-run.zip"
    with pytest.raises(ValueError, match="DESTINATION_MUST_BE_SEPARATE"):
        export_package(**args)
    assert not (args["run_dir"] / "inside-run.zip").exists()


def test_unknown_zip_version_is_rejected_cleanly(simple_package):
    path, _, _ = simple_package
    data = bytearray(path.read_bytes())
    central = data.index(b"PK\x01\x02")
    data[central + 6 : central + 8] = (99).to_bytes(2, "little")
    path.write_bytes(data)
    with pytest.raises(ValueError):
        verify_package(path, simulate=True)


def test_member_count_limit_is_checked_before_zip_parser_allocation(
    simple_package, monkeypatch
):
    path, _, _ = simple_package
    data = bytearray(path.read_bytes())
    end = len(data) - 22
    data[end + 8 : end + 10] = (65535).to_bytes(2, "little")
    data[end + 10 : end + 12] = (65535).to_bytes(2, "little")
    path.write_bytes(data)

    def must_not_parse(*args, **kwargs):
        raise AssertionError("Untrusted entry count reached ZIP parser")

    monkeypatch.setattr(module.zipfile, "ZipFile", must_not_parse)
    with pytest.raises(ValueError):
        verify_package(path, simulate=True)
