"""Local registry, scoped identity, immutable intake and revocation tests."""

import copy
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from toolkit import authorization as module
from toolkit.authorization import (
    AuthorityRegistry,
    check_authorization,
    initialize_store,
    inspect_decision,
    load_registry,
    read_json,
    record_decision,
)
from toolkit.contracts import Authorization, Policy

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def registry(tmp_path):
    policy = Policy.load(
        ROOT / "config/policies/teaching_river.yaml",
        config_path=ROOT / "config/teaching_example.yaml",
    )
    definition = AuthorityRegistry.from_dict(
        read_json(ROOT / "config/registries/teaching_river.json")
    )
    directory = tmp_path / "authority"
    initialize_store(directory, definition)
    context = dict(
        action="release",
        scope_digest="a" * 64,
        policy_digest=policy.content_digest,
        purpose="classroom_drought_summary",
        classifications=["PUBLIC"],
        recipients=["fictional_classroom_partner"],
        artifact_ids=["annual"],
        conditions=[],
        simulation=True,
    )
    return directory, policy, context


def decision(**changes):
    now = datetime.now(timezone.utc)
    data = dict(
        schema_version="idsov-lifecycle-v1",
        authorization_id="approval-1",
        action="release",
        issuer="fictional_river_steward",
        role="fictional_data_steward",
        registry_reference="simulation:teaching_river",
        evidence_reference="fictional:review/1",
        scope_digest="a" * 64,
        decision="approved",
        issued_utc=(now - timedelta(minutes=1)).isoformat(),
        expires_utc=(now + timedelta(hours=1)).isoformat(),
        supersedes=None,
        simulation=True,
    )
    return Authorization.from_dict(dict(data, **changes))


def record(registry, auth):
    directory, policy, context = registry
    record_decision(directory, policy, context, auth, simulate=True)


def evaluate(registry, auth):
    directory, policy, context = registry
    return check_authorization(directory, policy, context, auth, simulate=True)


def test_unrecorded_then_recorded_approval_and_altered_claim(registry):
    auth = decision()
    assert evaluate(registry, auth).reason == "UNRECORDED_OR_ALTERED_AUTHORIZATION"
    record(registry, auth)
    assert evaluate(registry, auth).allowed
    assert inspect_decision(registry[0], auth.authorization_id) == auth
    altered = Authorization.from_dict(
        dict(auth.to_dict(), evidence_reference="fictional:altered")
    )
    assert evaluate(registry, altered).reason == "UNRECORDED_OR_ALTERED_AUTHORIZATION"
    with pytest.raises(ValueError, match="DUPLICATE"):
        record(registry, auth)


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"issuer": "analyst"}, "AUTHORITY_INACTIVE_OR_UNKNOWN"),
        ({"role": "analyst"}, "AUTHORITY_INACTIVE_OR_UNKNOWN"),
        ({"registry_reference": "other"}, "REGISTRY_OR_POLICY_MISMATCH"),
        ({"scope_digest": "b" * 64}, "SCOPE_MISMATCH"),
        ({"simulation": False}, "MODE_MISMATCH"),
        (
            {"issued_utc": "2099-01-01T00:00:00Z", "expires_utc": None},
            "FUTURE_ISSUANCE",
        ),
        (
            {
                "issued_utc": "2000-01-01T00:00:00Z",
                "expires_utc": "2001-01-01T00:00:00Z",
            },
            "AUTHORIZATION_EXPIRED",
        ),
    ],
)
def test_invalid_intake(registry, changes, reason):
    with pytest.raises(ValueError, match=reason):
        record(registry, decision(**changes))


def test_revocation_supersession_is_persistent_and_not_bypassed(registry):
    original = decision()
    record(registry, original)
    revoked = decision(
        authorization_id="revoke-1",
        decision="revoked",
        supersedes=original.authorization_id,
    )
    record(registry, revoked)
    assert evaluate(registry, original).reason == "AUTHORIZATION_SUPERSEDED"
    assert evaluate(registry, revoked).reason == "DECISION_REVOKED"
    with pytest.raises(ValueError, match="DUPLICATE"):
        record(registry, decision(authorization_id="new-root"))
    with pytest.raises(ValueError, match="ALREADY_SUPERSEDED"):
        record(
            registry,
            decision(authorization_id="branch", supersedes=original.authorization_id),
        )
    # Explicit reauthorization may supersede revocation; old IDs remain invalid.
    replacement = decision(
        authorization_id="replacement", supersedes=revoked.authorization_id
    )
    record(registry, replacement)
    assert evaluate(registry, replacement).allowed
    assert not evaluate(registry, original).allowed


def test_expiry_does_not_revive_superseded_approval(registry, monkeypatch):
    original = decision(expires_utc=None)
    record(registry, original)
    replacement = decision(
        authorization_id="replacement", supersedes=original.authorization_id
    )
    record(registry, replacement)

    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat(replacement.expires_utc) + timedelta(
                seconds=1
            )

    monkeypatch.setattr(module, "datetime", Later)
    assert evaluate(registry, replacement).reason == "AUTHORIZATION_EXPIRED"
    assert evaluate(registry, original).reason == "AUTHORIZATION_SUPERSEDED"


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("active", False, "AUTHORITY_INACTIVE_OR_UNKNOWN"),
        ("artifact_ids", ["monthly"], "AUTHORITY_SCOPE_DENIED"),
        ("classifications", ["COMMUNITY"], "AUTHORITY_SCOPE_DENIED"),
        ("actions", ["execute"], "AUTHORITY_SCOPE_DENIED"),
        ("valid_from", "2099-01-01T00:00:00Z", "AUTHORITY_NOT_YET_VALID"),
        ("expires_utc", "2001-01-01T00:00:00Z", "AUTHORITY_EXPIRED"),
    ],
)
def test_current_registry_edits_change_effective_authority(
    registry, field, value, reason
):
    auth = decision()
    record(registry, auth)
    path = registry[0] / "registry.json"
    data = read_json(path)
    data["grants"][0][field] = value
    path.write_text(json.dumps(data))
    assert evaluate(registry, auth).reason == reason


def test_registry_binding_schema_and_modes(registry):
    directory, policy, _ = registry
    with pytest.raises(ValueError, match="MODE_MISMATCH"):
        load_registry(directory, policy, simulate=False)
    path = directory / "registry.json"
    data = read_json(path)
    data["policy_digest"] = "b" * 64
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="POLICY_BINDING"):
        load_registry(directory, policy, simulate=True)
    with pytest.raises(ValueError):
        AuthorityRegistry.from_dict(dict(data, extra=True))
    with pytest.raises(FileExistsError):
        initialize_store(directory, AuthorityRegistry.from_dict(data))


def test_predecessors_must_exist_and_bind_the_same_scope(registry):
    with pytest.raises(ValueError, match="MISSING_PREDECESSOR"):
        record(registry, decision(supersedes="missing"))
    with pytest.raises(ValueError, match="REVOCATION_REQUIRES"):
        record(registry, decision(decision="revoked"))
    auth = decision()
    record(registry, auth)
    other = copy.deepcopy(registry[2])
    other["scope_digest"] = "b" * 64
    with pytest.raises(ValueError, match="INVALID_PREDECESSOR"):
        record_decision(
            registry[0],
            registry[1],
            other,
            decision(
                scope_digest="b" * 64,
                authorization_id="other",
                supersedes=auth.authorization_id,
            ),
            simulate=True,
        )


def test_windows_acl_boundary_and_verification_failure(monkeypatch):
    owner = "S-1-5-21-steward"
    safe = {
        "owner": owner,
        "rules": [dict(sid=owner, rights=0x1F01FF, allow=True, inherit_only=False)],
    }
    module._check_windows_acls([safe, safe, safe], 1)
    unsafe = copy.deepcopy(safe)
    unsafe["rules"].append(
        dict(sid="S-1-1-0", rights=2, allow=True, inherit_only=False)
    )
    with pytest.raises(ValueError, match="UNPROTECTED_STORE_ACL"):
        module._check_windows_acls([safe, unsafe, safe], 1)
    bad_parent = copy.deepcopy(unsafe)
    bad_parent["rules"][-1]["rights"] = 64
    with pytest.raises(ValueError, match="UNPROTECTED_STORE_ACL"):
        module._check_windows_acls([safe, safe, bad_parent], 1)

    def failed(*args, **kwargs):
        raise OSError("ACL inspection unavailable")

    monkeypatch.setattr(module.subprocess, "check_output", failed)
    with pytest.raises(ValueError, match="ACL_VERIFICATION_FAILED"):
        module._windows_acls([Path("store")])


def test_operational_intake_requires_current_os_principal(registry, monkeypatch):
    directory, fictional_policy, context = registry
    data = fictional_policy.to_dict()
    data["simulation"] = False
    policy = Policy.from_dict(data)
    definition = read_json(directory / "registry.json")
    definition.update(
        registry_id="local:principal-test",
        simulation=False,
        policy_digest=policy.content_digest,
    )
    definition["grants"][0]["principal"] = "uid:steward-test"
    (directory / "registry.json").write_text(json.dumps(definition))
    context = dict(context, simulation=False, policy_digest=policy.content_digest)
    auth = decision(simulation=False, registry_reference="local:principal-test")
    # Isolate the identity mapping from the independently tested OS ACL adapter.
    monkeypatch.setattr(module, "_protected", lambda _: None)
    monkeypatch.setattr(module, "principal", lambda: "uid:analyst-test")
    with pytest.raises(ValueError, match="ISSUER_PRINCIPAL_MISMATCH"):
        record_decision(directory, policy, context, auth, simulate=False)
    monkeypatch.setattr(module, "principal", lambda: "uid:steward-test")
    record_decision(directory, policy, context, auth, simulate=False)
    assert check_authorization(directory, policy, context, auth, simulate=False).allowed


def test_revocation_expiry_never_revives_approval(registry, monkeypatch):
    original = decision(expires_utc=None)
    record(registry, original)
    revoked = decision(
        authorization_id="revoke-expiring",
        decision="revoked",
        supersedes=original.authorization_id,
    )
    record(registry, revoked)

    class Later(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.fromisoformat(revoked.expires_utc) + timedelta(hours=2)

    monkeypatch.setattr(module, "datetime", Later)
    assert evaluate(registry, revoked).reason == "DECISION_REVOKED"
    assert evaluate(registry, original).reason == "AUTHORIZATION_SUPERSEDED"


def test_unresolved_policy_cannot_be_approved_and_free_text_is_not_executed(registry):
    directory, old, context = registry
    data = old.to_dict()
    data["release_review"] = "requires_review"
    policy = Policy.from_dict(data)
    definition = read_json(directory / "registry.json")
    definition["policy_digest"] = policy.content_digest
    (directory / "registry.json").write_text(json.dumps(definition))
    context = dict(context, policy_digest=policy.content_digest)
    with pytest.raises(ValueError, match="GOVERNANCE_UNRESOLVED"):
        record_decision(directory, policy, context, decision(), simulate=True)
    # An allow-scoped policy still cannot silently interpret an arbitrary condition.
    definition["policy_digest"] = old.content_digest
    (directory / "registry.json").write_text(json.dumps(definition))
    context = dict(
        context, policy_digest=old.content_digest, conditions=["needs another review"]
    )
    with pytest.raises(ValueError, match="UNSUPPORTED_CONDITIONS"):
        record_decision(directory, old, context, decision(), simulate=True)
