"""Version 1 lifecycle contracts. Validation is not authorization."""

from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path, PurePosixPath
from types import UnionType
from typing import Any, get_args, get_origin, get_type_hints

SCHEMA_VERSION = "idsov-lifecycle-v1"


def canonical_json(value: Any) -> str:
    """Canonical UTF-8 JSON profile: sorted keys, compact, finite values only.

    This is a toolkit serialization profile, not an RFC 8785 implementation.
    """

    def check(item):
        if item is None or type(item) in {str, bool, int}:
            return
        if type(item) is float and math.isfinite(item):
            return
        if type(item) is list:
            for child in item:
                check(child)
            return
        if type(item) is dict and all(type(key) is str for key in item):
            for child in item.values():
                check(child)
            return
        raise ValueError("Expected JSON values with text keys and finite numbers")

    check(value)
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def digest(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def file_digest(path: str | Path) -> str:
    hasher = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _hash(value: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("Expected lowercase SHA-256 digest")


def _time(value: str) -> datetime:
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.utcoffset() is None or result.utcoffset().total_seconds() != 0:
        raise ValueError("Timestamp must include UTC offset")
    return result


def _path(value: str) -> None:
    if (
        "\\" in value
        or ":" in value
        or value.startswith("/")
        or any(part in {"", ".", ".."} for part in value.split("/"))
        or PurePosixPath(value).is_absolute()
    ):
        raise ValueError("Expected safe relative POSIX path")


def _choice(value: str, allowed: set[str]) -> None:
    if value not in allowed:
        raise ValueError(f"Unsupported value: {value}")


def _typed(value: Any, annotation: Any, *, decode: bool = False) -> Any:
    origin, args = get_origin(annotation), get_args(annotation)
    if origin is UnionType:
        for candidate in args:
            try:
                return _typed(value, candidate, decode=decode)
            except (ValueError, TypeError):
                continue
        raise ValueError("Value does not match union")
    if annotation is Any:
        canonical_json(value)
        return value
    if origin is list:
        if type(value) is not list:
            raise ValueError("Expected list")
        return [_typed(item, args[0], decode=decode) for item in value]
    if origin is dict:
        if type(value) is not dict:
            raise ValueError("Expected mapping")
        return {
            _typed(k, args[0], decode=decode): _typed(v, args[1], decode=decode)
            for k, v in value.items()
        }
    if isinstance(annotation, type) and issubclass(annotation, Contract):
        if decode and type(value) is dict:
            return annotation.from_dict(value)
        if type(value) is not annotation:
            raise ValueError("Unexpected record type")
        value.validate()
        return value
    if type(value) is not annotation:
        raise ValueError(f"Expected {annotation}")
    if annotation is str and (not value.strip() or any(ord(c) < 32 for c in value)):
        raise ValueError("Expected nonempty text without control characters")
    if annotation is float and not math.isfinite(value):
        raise ValueError("Expected finite number")
    return value


@dataclass(frozen=True)
class Contract:
    schema_version: str

    def __post_init__(self):
        self.validate()

    def validate(self) -> None:
        for name, annotation in get_type_hints(type(self)).items():
            _typed(getattr(self, name), annotation)
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError("Unsupported schema version")
        self._validate()

    def _validate(self) -> None:
        pass

    @classmethod
    def from_dict(cls, value: dict):
        if type(value) is not dict or set(value) != {f.name for f in fields(cls)}:
            raise ValueError("Missing or unknown contract fields")
        hints = get_type_hints(cls)
        return cls(
            **{
                key: _typed(item, hints[key], decode=True)
                for key, item in value.items()
            }
        )

    def to_dict(self) -> dict:
        self.validate()
        return asdict(self)

    def to_json(self) -> str:
        return canonical_json(self.to_dict())

    @property
    def content_digest(self) -> str:
        return digest(self.to_dict())


@dataclass(frozen=True)
class Workflow(Contract):
    workflow_id: str
    version: str
    entry_point: str
    parameters: dict[str, Any]
    inputs: list[str]
    outputs: list[str]
    network: str

    def _validate(self):
        _choice(self.network, {"disabled"})
        if not self.inputs or not self.outputs:
            raise ValueError("Workflow requires inputs and outputs")
        for paths in (self.inputs, self.outputs):
            if len(paths) != len(set(paths)):
                raise ValueError("Duplicate workflow paths")
            for path in paths:
                _path(path)


@dataclass(frozen=True)
class Authority(Contract):
    authority_id: str
    role: str
    actions: list[str]

    def _validate(self):
        if not self.actions or len(set(self.actions)) != len(self.actions):
            raise ValueError("Authority requires distinct actions")
        for action in self.actions:
            _choice(action, {"execute", "release"})


@dataclass(frozen=True)
class Policy(Contract):
    policy_id: str
    version: str
    nation_config: str
    nation_config_digest: str
    simulation: bool
    authorities: list[Authority]
    purposes: list[str]
    recipients: list[str]
    classifications: list[str]
    release_review: str

    def _validate(self):
        _path(self.nation_config)
        _hash(self.nation_config_digest)
        _choice(self.release_review, {"required", "requires_review", "deny"})
        for values in (self.purposes, self.recipients, self.classifications):
            if not values or len(values) != len(set(values)):
                raise ValueError("Policy requires distinct nonempty lists")
        ids = [a.authority_id for a in self.authorities]
        if not ids or len(ids) != len(set(ids)):
            raise ValueError("Policy requires distinct authorities")
        if {"UNCLASSIFIED", "GITIGNORED"} & set(self.classifications):
            raise ValueError("Explicit access classifications required")

    @classmethod
    def load(
        cls,
        policy_path: str | Path,
        *,
        config_path: str | Path,
        operational: bool = False,
    ) -> Policy:
        """Both paths are explicit; never consult environment or teaching fallback.

        nation_config is repository-relative metadata. config_path is the actual
        file selected by the caller; its exact bytes must match the binding.
        """
        import yaml

        from toolkit.sovereignty import NationConfig

        class UniqueLoader(yaml.SafeLoader):
            pass

        def unique_mapping(loader, node):
            result = {}
            for key_node, value_node in node.value:
                key = loader.construct_object(key_node)
                if type(key) is not str or key in result:
                    raise ValueError("Duplicate or non-text YAML key")
                result[key] = loader.construct_object(value_node)
            return result

        UniqueLoader.add_constructor(
            yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping
        )
        policy = cls.from_dict(
            yaml.load(Path(policy_path).read_text("utf-8"), Loader=UniqueLoader)
        )
        config = NationConfig.from_yaml(config_path)
        if config.validate():
            raise ValueError("Invalid Nation configuration")
        if file_digest(config_path) != policy.nation_config_digest:
            raise ValueError("Nation configuration digest mismatch")
        tiers = {tier["id"] for tier in config.classification_tiers}
        if not set(policy.classifications) <= tiers:
            raise ValueError("Unknown Nation classification")
        if config.teaching and not policy.simulation:
            raise ValueError("Teaching configuration requires simulation policy")
        if operational and (config.teaching or policy.simulation):
            raise ValueError("Operational use rejects teaching/simulation policy")
        return policy


@dataclass(frozen=True)
class Artifact(Contract):
    artifact_id: str
    media_type: str
    sha256: str
    size: int
    private_path: str
    parents: list[str]
    classification: str
    release_state: str

    def _validate(self):
        _hash(self.sha256)
        _path(self.private_path)
        if self.size < 0:
            raise ValueError("Negative artifact size")
        if self.artifact_id in self.parents or len(set(self.parents)) != len(
            self.parents
        ):
            raise ValueError("Invalid parent references")
        if self.classification in {"UNCLASSIFIED", "GITIGNORED"}:
            raise ValueError("Explicit classification required")
        _choice(self.release_state, {"pending"})


@dataclass(frozen=True)
class Run(Contract):
    run_id: str
    status: str
    started_utc: str
    finished_utc: str
    input_digests: dict[str, str]
    workflow_digest: str
    code_digest: str
    environment_digest: str
    parameters: dict[str, Any]
    policy_digest: str
    artifacts: list[Artifact]
    synthetic: bool
    simulation: bool

    def _validate(self):
        _choice(self.status, {"completed", "failed"})
        if _time(self.finished_utc) < _time(self.started_utc):
            raise ValueError("Run ends before start")
        if not self.input_digests:
            raise ValueError("Run requires inputs")
        for value in [
            *self.input_digests.values(),
            self.workflow_digest,
            self.code_digest,
            self.environment_digest,
            self.policy_digest,
        ]:
            _hash(value)
        ids = [a.artifact_id for a in self.artifacts]
        if len(ids) != len(set(ids)) or set(ids) & set(self.input_digests):
            raise ValueError("Duplicate lineage identifiers")
        if self.status == "completed" and not ids:
            raise ValueError("Completed run requires artifacts")
        known = set(self.input_digests) | set(ids)
        graph = {a.artifact_id: a.parents for a in self.artifacts}

        def visit(node, active):
            if node in active:
                raise ValueError("Lineage cycle")
            for parent in graph.get(node, []):
                if parent not in known:
                    raise ValueError("Missing lineage parent")
                visit(parent, active | {node})

        for node in graph:
            visit(node, set())
        if self.synthetic and not self.simulation:
            raise ValueError("Synthetic demonstration requires simulation")


@dataclass(frozen=True)
class Authorization(Contract):
    authorization_id: str
    action: str
    issuer: str
    role: str
    registry_reference: str
    evidence_reference: str
    scope_digest: str
    decision: str
    issued_utc: str
    expires_utc: str | None
    supersedes: str | None
    simulation: bool

    def _validate(self):
        _choice(self.action, {"execute", "release"})
        _choice(self.decision, {"approved", "denied", "revoked", "requires_review"})
        _hash(self.scope_digest)
        issued = _time(self.issued_utc)
        if self.expires_utc is not None and _time(self.expires_utc) <= issued:
            raise ValueError("Expiry must follow issuance")
        if self.supersedes == self.authorization_id:
            raise ValueError("Authorization cannot supersede itself")


@dataclass(frozen=True)
class ReleaseRequest(Contract):
    request_id: str
    run_id: str
    artifact_digests: dict[str, str]
    metadata: dict[str, Any]
    recipients: list[str]
    purpose: str
    conditions: list[str]
    policy_digest: str
    simulation: bool

    def _validate(self):
        if not self.artifact_digests or not self.recipients:
            raise ValueError("Request requires artifacts and recipients")
        if len(self.recipients) != len(set(self.recipients)):
            raise ValueError("Duplicate recipients")
        for value in [*self.artifact_digests.values(), self.policy_digest]:
            _hash(value)


@dataclass(frozen=True)
class ExportManifest(Contract):
    release_reference: str
    request_digest: str
    members: dict[str, str]
    conditions: list[str]
    simulation: bool

    def _validate(self):
        _hash(self.request_digest)
        if not self.members:
            raise ValueError("Export requires members")
        for path, value in self.members.items():
            _path(path)
            _hash(value)
