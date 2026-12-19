"""M0 contracts: fail-closed validation and teaching compatibility."""

import copy
import json
from pathlib import Path

import pytest
import yaml

from toolkit.contracts import (
    SCHEMA_VERSION,
    Artifact,
    Authorization,
    ExportManifest,
    Policy,
    ReleaseRequest,
    Run,
    Workflow,
    canonical_json,
    digest,
    file_digest,
)
from toolkit.provenance import ProvenanceRecord

ROOT = Path(__file__).resolve().parents[1]
H = "a" * 64


@pytest.fixture
def records():
    base = {"schema_version": SCHEMA_VERSION}
    artifact = dict(
        base,
        artifact_id="annual",
        media_type="text/csv",
        sha256=H,
        size=10,
        private_path="results/annual.csv",
        parents=["input"],
        classification="PUBLIC",
        release_state="pending",
    )
    return {
        Workflow: dict(
            base,
            workflow_id="drought_summary",
            version="1",
            entry_point="drought_summary_v1",
            parameters={"divisions": [7, 8]},
            inputs=["input.csv"],
            outputs=["annual.csv"],
            network="disabled",
        ),
        Artifact: artifact,
        Run: dict(
            base,
            run_id="run-1",
            status="completed",
            started_utc="2026-12-18T00:00:00Z",
            finished_utc="2026-12-18T00:01:00+00:00",
            input_digests={"input": H},
            workflow_digest=H,
            code_digest=H,
            environment_digest=H,
            parameters={},
            policy_digest=H,
            artifacts=[artifact],
            synthetic=True,
            simulation=True,
        ),
        Authorization: dict(
            base,
            authorization_id="decision-1",
            action="release",
            issuer="fictional_steward",
            role="steward",
            registry_reference="private:registry/1",
            evidence_reference="private:evidence/1",
            scope_digest=H,
            decision="approved",
            issued_utc="2026-12-18T00:00:00Z",
            expires_utc=None,
            supersedes=None,
            simulation=True,
        ),
        ReleaseRequest: dict(
            base,
            request_id="request-1",
            run_id="run-1",
            artifact_digests={"annual": H},
            metadata={"title": "Demo"},
            recipients=["fictional_partner"],
            purpose="teaching",
            conditions=[],
            policy_digest=H,
            simulation=True,
        ),
        ExportManifest: dict(
            base,
            release_reference="demo-1",
            request_digest=H,
            members={"annual.csv": H},
            conditions=[],
            simulation=True,
        ),
        Policy: yaml.safe_load(
            (ROOT / "config/policies/teaching_river.yaml").read_text()
        ),
    }


def test_round_trip_all_contracts(records):
    for cls, data in records.items():
        record = cls.from_dict(data)
        assert cls.from_dict(json.loads(record.to_json())) == record
        assert record.content_digest == digest(data)


def test_reject_unknown_missing_versions_and_types(records):
    for cls, original in records.items():
        for key, value in [
            ("unexpected", True),
            ("schema_version", "future"),
            ("schema_version", 1),
        ]:
            with pytest.raises(ValueError):
                cls.from_dict(dict(original, **{key: value}))
        for key in original:
            missing = dict(original)
            missing.pop(key)
            with pytest.raises(ValueError):
                cls.from_dict(missing)


@pytest.mark.parametrize(
    "cls,key,value",
    [
        (Artifact, "sha256", "invalid"),
        (Artifact, "size", True),
        (Artifact, "size", -1),
        (Artifact, "release_state", "approved"),
        (Artifact, "classification", "UNCLASSIFIED"),
        (Artifact, "private_path", "../secret"),
        (Artifact, "private_path", "C:/secret"),
        (Artifact, "private_path", "a\\b"),
        (Artifact, "private_path", "/secret"),
        (Artifact, "private_path", "a//b"),
        (Workflow, "network", "enabled"),
        (Workflow, "parameters", {"x": float("nan")}),
        (Authorization, "issued_utc", "2026-12-18T00:00:00"),
        (Authorization, "expires_utc", "2026-01-01T00:00:00Z"),
        (Authorization, "decision", "maybe"),
        (Authorization, "issuer", ""),
        (ReleaseRequest, "recipients", []),
        (ExportManifest, "members", {"../secret": H}),
        (Policy, "release_review", "automatic"),
        (Policy, "simulation", "true"),
    ],
)
def test_malformed_security_fields(records, cls, key, value):
    with pytest.raises(ValueError):
        cls.from_dict(dict(records[cls], **{key: value}))


def test_nested_records_and_lineage(records):
    bad = copy.deepcopy(records[Policy])
    bad["authorities"][0]["extra"] = "not permitted"
    with pytest.raises(ValueError):
        Policy.from_dict(bad)
    for parents in (["missing"], ["annual"], ["input", "input"]):
        bad = copy.deepcopy(records[Run])
        bad["artifacts"][0]["parents"] = parents
        with pytest.raises(ValueError):
            Run.from_dict(bad)
    bad = copy.deepcopy(records[Run])
    second = dict(bad["artifacts"][0], artifact_id="second", parents=["annual"])
    bad["artifacts"][0]["parents"] = ["second"]
    bad["artifacts"].append(second)
    with pytest.raises(ValueError, match="cycle"):
        Run.from_dict(bad)


def test_simulation_flags_are_strict_and_synthetic_is_simulation(records):
    with pytest.raises(ValueError, match="simulation"):
        Run.from_dict(dict(records[Run], simulation=False))
    with pytest.raises(ValueError):
        Authorization.from_dict(dict(records[Authorization], simulation=0))


def test_profiles_bind_explicit_config_and_have_different_review_requirements():
    river = Policy.load(
        ROOT / "config/policies/teaching_river.yaml",
        config_path=ROOT / "config/teaching_example.yaml",
    )
    mountain = Policy.load(
        ROOT / "config/policies/teaching_mountain.yaml",
        config_path=ROOT / "config/teaching_second_nation.yaml",
    )
    assert river.simulation and mountain.simulation
    assert river.release_review == "required"
    assert mountain.release_review == "requires_review"
    assert river.nation_config_digest != mountain.nation_config_digest
    for name, config in [
        ("river", "teaching_example.yaml"),
        ("mountain", "teaching_second_nation.yaml"),
    ]:
        with pytest.raises(ValueError, match="Operational"):
            Policy.load(
                ROOT / f"config/policies/teaching_{name}.yaml",
                config_path=ROOT / "config" / config,
                operational=True,
            )


def test_no_fallback_and_altered_binding(tmp_path, monkeypatch):
    path = ROOT / "config/policies/teaching_river.yaml"
    monkeypatch.setenv("IDSOV_CONFIG", str(ROOT / "config/teaching_example.yaml"))
    with pytest.raises(FileNotFoundError):
        Policy.load(path, config_path=tmp_path / "absent.yaml")
    altered = tmp_path / "altered.yaml"
    altered.write_bytes((ROOT / "config/teaching_example.yaml").read_bytes() + b"\n")
    with pytest.raises(ValueError, match="digest mismatch"):
        Policy.load(path, config_path=altered)
    with pytest.raises(TypeError):
        Policy.load(path)


def test_teaching_cannot_be_relabelled_operational(tmp_path):
    data = yaml.safe_load((ROOT / "config/policies/teaching_river.yaml").read_text())
    data["simulation"] = False
    path = tmp_path / "policy.yaml"
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError, match="Teaching"):
        Policy.load(path, config_path=ROOT / "config/teaching_example.yaml")
    data["simulation"] = True
    data["classifications"] = ["UNKNOWN"]
    path.write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError, match="classification"):
        Policy.load(path, config_path=ROOT / "config/teaching_example.yaml")


def test_digests_canonicalization_and_mutation_revalidation(records, tmp_path):
    assert digest({"b": 2, "a": 1}) == digest({"a": 1, "b": 2})
    assert canonical_json({"title": "River"}) == '{"title":"River"}'
    request = ReleaseRequest.from_dict(records[ReleaseRequest])
    for key, value in [
        ("recipients", ["other"]),
        ("purpose", "other"),
        ("metadata", {"title": "changed"}),
        ("policy_digest", "b" * 64),
        ("artifact_digests", {"annual": "b" * 64}),
    ]:
        assert (
            ReleaseRequest.from_dict(
                dict(records[ReleaseRequest], **{key: value})
            ).content_digest
            != request.content_digest
        )
    request.artifact_digests["annual"] = "invalid"
    with pytest.raises(ValueError):
        request.to_json()
    path = tmp_path / "input"
    path.write_bytes(b"abc")
    import hashlib

    assert file_digest(path) == hashlib.sha256(b"abc").hexdigest()


def test_existing_teaching_publication_guard():
    with pytest.raises(ValueError, match="Teaching"):
        ProvenanceRecord(
            "demo",
            "synthetic",
            classification="PUBLIC",
            teaching=True,
            publication_status="approved",
            approval_evidence="fictional",
            approval_reviewer="fictional",
            approval_date="2026-12-18",
        )


def test_duplicate_yaml_fields_rejected(tmp_path):
    source = ROOT / "config/policies/teaching_river.yaml"
    path = tmp_path / "duplicate.yaml"
    path.write_text(source.read_text() + "\nsimulation: false\n")
    with pytest.raises(ValueError, match="Duplicate"):
        Policy.load(path, config_path=ROOT / "config/teaching_example.yaml")


def test_direct_construction_requires_typed_nested_records(records):
    with pytest.raises(ValueError, match="record type"):
        Policy(**records[Policy])


def test_failed_run_and_invalid_timestamps(records):
    failed = dict(records[Run], status="failed", artifacts=[])
    assert Run.from_dict(failed).status == "failed"
    for changes in [
        dict(artifacts=[]),
        dict(finished_utc="2025-01-01T00:00:00Z"),
        dict(started_utc="2026-12-18T00:00:00+01:00"),
    ]:
        with pytest.raises(ValueError):
            Run.from_dict(dict(records[Run], **changes))


def test_operational_profile_mode_does_not_assert_authority(tmp_path):
    # A nonteaching config can be structurally accepted, but this grants no action.
    config = yaml.safe_load((ROOT / "config/teaching_example.yaml").read_text())
    config["teaching"] = False
    config_path = tmp_path / "nation.yaml"
    config_path.write_text(yaml.safe_dump(config))
    policy = yaml.safe_load((ROOT / "config/policies/teaching_river.yaml").read_text())
    policy.update(simulation=False, nation_config_digest=file_digest(config_path))
    policy_path = tmp_path / "policy.yaml"
    policy_path.write_text(yaml.safe_dump(policy))
    assert not Policy.load(
        policy_path, config_path=config_path, operational=True
    ).simulation


@pytest.mark.parametrize(
    "value", [{1: "integer key"}, {"x": (1, 2)}, {"x": float("inf")}]
)
def test_canonical_json_rejects_non_json_values(value):
    with pytest.raises(ValueError):
        canonical_json(value)
