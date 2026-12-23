"""A standalone local synthetic demonstration shared by lesson 12 and operators."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from toolkit.authorization import (
    AuthorityRegistry,
    check_authorization,
    execution_context,
    initialize_store,
    read_json,
    record_decision,
    write_new,
)
from toolkit.contracts import Authorization, Policy, Run, digest
from toolkit.export import export_package, verify_package
from toolkit.policy import evaluate_policy
from toolkit.provenance import run_lineage
from toolkit.release import release_context, request_release
from toolkit.runner import prepare, run, runtime_lock


def _claim(scope_digest, policy, action, *, decision="approved", supersedes=None):
    authority = policy.authorities[0]
    now = datetime.now(timezone.utc)
    return Authorization(
        "idsov-lifecycle-v1",
        "fictional-" + uuid.uuid4().hex,
        action,
        authority.authority_id,
        authority.role,
        f"simulation:{policy.policy_id}",
        "fictional:lesson-12-exercise-not-real-approval",
        scope_digest,
        decision,
        now.isoformat(),
        None if decision == "revoked" else (now + timedelta(hours=1)).isoformat(),
        supersedes,
        True,
    )


def run_demo(assets_root: str | Path, workspace: str | Path, *, progress=None) -> dict:
    """Use explicit fictional assets, never IDSOV_CONFIG or a working nation.yaml.

    This is an orchestration exercise, not an independent review or real approval.
    Every invocation needs a new, empty workspace path.
    """

    def step(code, message):
        if progress is not None:
            progress(code, message)

    assets = Path(assets_root).resolve(strict=True)
    workspace = Path(workspace).absolute()
    workspace.mkdir(parents=False, exist_ok=False)
    config = assets / "config/teaching_example.yaml"
    policy_path = assets / "config/policies/teaching_river.yaml"
    policy = Policy.load(policy_path, config_path=config)
    registry = workspace / "authority"
    initialize_store(
        registry,
        AuthorityRegistry.from_dict(
            read_json(assets / "config/registries/teaching_river.json")
        ),
    )
    step("FICTIONAL_AUTHORITY", "Created a local fictional authority store.")
    lock = workspace / "runtime-lock.json"
    write_new(lock, runtime_lock())
    settings = dict(
        workflow_path=assets / "examples/workflows/drought_summary.yaml",
        config_path=config,
        policy_path=policy_path,
        input_root=assets / "examples/data",
        lock_path=lock,
        purpose="classroom_drought_summary",
        classification="PUBLIC",
        simulate=True,
        registry_path=registry,
    )
    prepared = prepare(**settings)
    context = execution_context(prepared.scope)
    execution = _claim(digest(prepared.scope), policy, "execute")
    record_decision(registry, policy, context, execution, simulate=True)
    directories = [
        run(workspace=workspace / "runs", authorization=execution, **settings)
        for _ in range(2)
    ]
    directory = directories[0]
    step("LOCAL_ANALYSIS", "Completed two synthetic runs; artifacts remain pending.")
    lineage = run_lineage(Run.from_dict(read_json(directory / "run.json")))
    write_new(workspace / "lineage.json", lineage)
    review_path = workspace / "release-request.json"
    review = request_release(
        directory,
        policy,
        artifact_ids=["annual"],
        recipients=["fictional_classroom_partner"],
        purpose="classroom_drought_summary",
        metadata={
            "title": "Synthetic classroom drought summary; no actual Nation findings"
        },
        conditions=[],
        registry_path=registry,
        simulate=True,
        output=review_path,
    )
    release_scope = release_context(
        review, directory, policy, registry_path=registry, simulate=True
    )
    release = _claim(review.content_digest, policy, "release")
    release_file = workspace / "release.json"
    write_new(release_file, release.to_dict())
    export_settings = dict(
        run_dir=directory,
        request_path=review_path,
        authorization_path=release_file,
        policy_path=policy_path,
        config_path=config,
        registry_path=registry,
        simulate=True,
    )
    denied = False
    try:
        export_package(**export_settings, destination=workspace / "unrecorded.zip")
    except ValueError as error:
        if "UNRECORDED" not in str(error):
            raise
        denied = True
    if not denied or (workspace / "unrecorded.zip").exists():
        raise AssertionError("Unrecorded export was not blocked")
    step("EXPORT_BLOCKED", "Export without a recorded release decision was blocked.")
    record_decision(registry, policy, release_scope, release, simulate=True)
    package = workspace / "approved.zip"
    export_result = export_package(**export_settings, destination=package)
    verified = verify_package(
        package,
        expected_review=review,
        expected_sha256=export_result["sha256"],
        simulate=True,
    )
    step(
        "SIMULATED_EXPORT",
        "Recorded fictional approval and verified simulated package.",
    )
    tampered = workspace / "tampered.zip"
    tampered.write_bytes(package.read_bytes() + b"altered after packaging")
    tamper_denied = False
    try:
        verify_package(tampered, expected_review=review, simulate=True)
    except ValueError:
        tamper_denied = True
    if not tamper_denied:
        raise AssertionError("Tampered package accepted")
    step("TAMPER_REJECTED", "Altered package was rejected.")
    revocation = _claim(
        review.content_digest,
        policy,
        "release",
        decision="revoked",
        supersedes=release.authorization_id,
    )
    record_decision(registry, policy, release_scope, revocation, simulate=True)
    effective = check_authorization(
        registry, policy, release_scope, release, simulate=True
    )
    revoked = False
    try:
        export_package(**export_settings, destination=workspace / "revoked.zip")
    except ValueError as error:
        if "SUPERSEDED" not in str(error):
            raise
        revoked = True
    if not revoked or effective.allowed or (workspace / "revoked.zip").exists():
        raise AssertionError("Revoked export was not blocked")
    step("REVOCATION_ENFORCED", "Revocation blocked subsequent export.")
    mountain = Policy.load(
        assets / "config/policies/teaching_mountain.yaml",
        config_path=assets / "config/teaching_second_nation.yaml",
    )
    mountain_result = evaluate_policy(
        mountain,
        action="release",
        purpose=review.request.purpose,
        classifications=["PUBLIC"],
        recipients=review.request.recipients,
        conditions=[],
        simulation=True,
    )
    if mountain_result.outcome != "requires_review":
        raise AssertionError(
            "Second fictional governance profile did not require review"
        )
    report = {
        "schema_version": "idsov-demo-report-v1",
        "simulation": True,
        "run_directories": [str(p) for p in directories],
        "package": str(package),
        "package_sha256": export_result["sha256"],
        "request": str(review_path),
        "checks": {
            "unrecorded_export_blocked": denied,
            "tamper_rejected": tamper_denied,
            "revoked_export_blocked": revoked,
            "mountain_requires_review": True,
        },
        "verification": verified,
        "independent_human_review": "not_performed",
    }
    write_new(workspace / "demo-report.json", report)
    step("COMPLETE", "Exercise complete. Independent human review remains pending.")
    return report
