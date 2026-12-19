"""Content-bound release reviews. No data export is performed by M2."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path

from toolkit.authorization import (
    _is_link,
    check_authorization,
    execution_context,
    read_json,
    write_new,
)
from toolkit.contracts import (
    SCHEMA_VERSION,
    Authorization,
    Contract,
    Policy,
    ReleaseRequest,
    Run,
    Workflow,
    _hash,
    file_digest,
)


@dataclass(frozen=True)
class ReleaseReview(Contract):
    request: ReleaseRequest
    run_digest: str

    def _validate(self):
        _hash(self.run_digest)


def _local_file(root: Path, relative: str) -> Path:
    path = root / relative
    if not path.resolve(strict=True).is_relative_to(root):
        raise ValueError("ARTIFACT_PATH_ESCAPE")
    if any(_is_link(p) for p in [path, *path.parents] if p != root.parent):
        raise ValueError("SYMLINK_NOT_ALLOWED")
    if not path.is_file():
        raise ValueError("MISSING_ARTIFACT")
    return path


def verify_run(
    run_dir: str | Path, policy: Policy, *, registry_path: str | Path, simulate: bool
) -> Run:
    root = Path(run_dir).absolute()
    if root.is_symlink():
        raise ValueError("SYMLINK_NOT_ALLOWED")
    root = root.resolve(strict=True)
    run = Run.from_dict(read_json(_local_file(root, "run.json")))
    if run.status != "completed":
        raise ValueError("RUN_NOT_COMPLETED")
    if run.simulation != simulate or policy.simulation != simulate:
        raise ValueError("MODE_MISMATCH")
    if run.policy_digest != policy.content_digest:
        raise ValueError("POLICY_BINDING_MISMATCH")
    saved_policy = Policy.from_dict(read_json(_local_file(root, "policy.json")))
    workflow = Workflow.from_dict(read_json(_local_file(root, "workflow.json")))
    scope = read_json(_local_file(root, "execution_scope.json"))
    context = execution_context(scope)
    if (
        saved_policy.content_digest != run.policy_digest
        or workflow.content_digest != run.workflow_digest
        or scope["workflow_digest"] != run.workflow_digest
        or scope["policy_digest"] != run.policy_digest
        or scope["code_digest"] != run.code_digest
        or scope["environment_digest"] != run.environment_digest
        or scope["input_digests"] != run.input_digests
        or scope["parameters"] != run.parameters
        or scope["simulation"] != run.simulation
        or scope["synthetic"] != run.synthetic
    ):
        raise ValueError("RUN_PROVENANCE_MISMATCH")
    auth = Authorization.from_dict(read_json(_local_file(root, "authorization.json")))
    result = check_authorization(
        registry_path, policy, context, auth, simulate=simulate
    )
    if not result.allowed:
        raise ValueError(result.reason)
    if set(run.input_digests) != {"input"}:
        raise ValueError("UNSUPPORTED_INPUT_LINEAGE")
    source = _local_file(root, "inputs/observations.csv")
    if file_digest(source) != run.input_digests["input"]:
        raise ValueError("INPUT_CONTENT_MISMATCH")
    if {a.artifact_id for a in run.artifacts} != set(scope["artifact_ids"]):
        raise ValueError("ARTIFACT_INVENTORY_MISMATCH")
    for artifact in run.artifacts:
        path = _local_file(root, artifact.private_path)
        if (
            file_digest(path) != artifact.sha256
            or path.stat().st_size != artifact.size
            or artifact.classification != scope["classification"]
            or not artifact.parents
        ):
            raise ValueError("ARTIFACT_CONTENT_OR_GOVERNANCE_MISMATCH")
    return run


def release_context(
    review: ReleaseReview,
    run_dir: str | Path,
    policy: Policy,
    *,
    registry_path: str | Path,
    simulate: bool,
) -> dict:
    review.validate()
    run = verify_run(run_dir, policy, registry_path=registry_path, simulate=simulate)
    request = review.request
    if (
        review.run_digest != run.content_digest
        or request.run_id != run.run_id
        or request.policy_digest != run.policy_digest
        or request.simulation != run.simulation
    ):
        raise ValueError("RELEASE_BINDING_MISMATCH")
    artifacts = {a.artifact_id: a for a in run.artifacts}
    if any(
        key not in artifacts or artifacts[key].sha256 != sha
        for key, sha in request.artifact_digests.items()
    ):
        raise ValueError("RELEASE_ARTIFACT_MISMATCH")
    return dict(
        action="release",
        scope_digest=review.content_digest,
        policy_digest=policy.content_digest,
        purpose=request.purpose,
        classifications=[
            artifacts[key].classification for key in request.artifact_digests
        ],
        recipients=request.recipients,
        artifact_ids=list(request.artifact_digests),
        conditions=request.conditions,
        simulation=request.simulation,
    )


def request_release(
    run_dir: str | Path,
    policy: Policy,
    *,
    artifact_ids: list[str],
    recipients: list[str],
    purpose: str,
    metadata: dict,
    conditions: list[str],
    registry_path: str | Path,
    simulate: bool,
    output: str | Path,
) -> ReleaseReview:
    run = verify_run(run_dir, policy, registry_path=registry_path, simulate=simulate)
    artifacts = {a.artifact_id: a for a in run.artifacts}
    if (
        not artifact_ids
        or len(artifact_ids) != len(set(artifact_ids))
        or not set(artifact_ids) <= set(artifacts)
    ):
        raise ValueError("UNKNOWN_OR_DUPLICATE_RELEASE_ARTIFACT")
    request = ReleaseRequest(
        SCHEMA_VERSION,
        "request-" + uuid.uuid4().hex,
        run.run_id,
        {key: artifacts[key].sha256 for key in artifact_ids},
        metadata,
        recipients,
        purpose,
        conditions,
        policy.content_digest,
        simulate,
    )
    review = ReleaseReview(SCHEMA_VERSION, request, run.content_digest)
    release_context(
        review, run_dir, policy, registry_path=registry_path, simulate=simulate
    )
    write_new(output, review.to_dict())
    return review
