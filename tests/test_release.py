"""Release reviews bind bytes, lineage, metadata, policy and scope."""

import json

import pytest
from test_runner import approval
from test_runner import settings as settings

from toolkit.authorization import check_authorization, record_decision
from toolkit.contracts import Authorization, Policy
from toolkit.release import ReleaseReview, release_context, request_release
from toolkit.runner import _json, run


@pytest.fixture
def completed(settings, tmp_path):
    auth = approval(settings)
    path = run(workspace=tmp_path / "runs", authorization=auth, **settings)
    policy = Policy.load(settings["policy_path"], config_path=settings["config_path"])
    return path, policy


def make_review(completed, settings, tmp_path, **changes):
    directory, policy = completed
    values = dict(
        artifact_ids=["annual"],
        recipients=["fictional_classroom_partner"],
        purpose="classroom_drought_summary",
        metadata={"title": "Synthetic exercise"},
        conditions=[],
        registry_path=settings["registry_path"],
        simulate=True,
        output=tmp_path / "request.json",
    )
    return request_release(directory, policy, **dict(values, **changes))


def test_release_review_and_recorded_approval(completed, settings, tmp_path):
    review = make_review(completed, settings, tmp_path)
    assert ReleaseReview.from_dict(_json(tmp_path / "request.json")) == review
    context = release_context(
        review,
        completed[0],
        completed[1],
        registry_path=settings["registry_path"],
        simulate=True,
    )
    # Derive a distinct release claim from the classroom execution identity.
    data = _json(completed[0] / "authorization.json")
    data.update(
        authorization_id="release-1",
        action="release",
        scope_digest=review.content_digest,
        supersedes=None,
    )
    auth = Authorization.from_dict(data)
    result = check_authorization(
        settings["registry_path"], completed[1], context, auth, simulate=True
    )
    assert not result.allowed
    record_decision(
        settings["registry_path"], completed[1], context, auth, simulate=True
    )
    assert check_authorization(
        settings["registry_path"], completed[1], context, auth, simulate=True
    ).allowed
    assert all(
        a["release_state"] == "pending"
        for a in _json(completed[0] / "run.json")["artifacts"]
    )
    assert not (completed[0] / "export").exists()
    with pytest.raises(FileExistsError):
        make_review(completed, settings, tmp_path)


@pytest.mark.parametrize("target", ["annual", "monthly", "input", "run", "policy"])
def test_changed_local_bytes_or_governance_block_review(
    completed, settings, tmp_path, target
):
    directory, policy = completed
    review = make_review(completed, settings, tmp_path)
    if target in {"annual", "monthly"}:
        path = directory / f"results/{target}.csv"
        path.write_bytes(path.read_bytes() + b"\n")
    elif target == "input":
        path = directory / "inputs/observations.csv"
        path.write_bytes(path.read_bytes() + b"\n")
    elif target == "run":
        data = _json(directory / "run.json")
        data["artifacts"][0]["parents"] = []
        (directory / "run.json").write_text(json.dumps(data))
    else:
        data = policy.to_dict()
        data["version"] = "2"
        policy = Policy.from_dict(data)
    with pytest.raises(ValueError):
        release_context(
            review,
            directory,
            policy,
            registry_path=settings["registry_path"],
            simulate=True,
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("metadata", {"title": "changed"}),
        ("purpose", "changed"),
        ("recipients", ["other"]),
        ("conditions", ["new condition"]),
    ],
)
def test_changed_request_requires_new_authorization(
    completed, settings, tmp_path, field, value
):
    review = make_review(completed, settings, tmp_path)
    data = review.to_dict()
    data["request"][field] = value
    assert ReleaseReview.from_dict(data).content_digest != review.content_digest


def test_release_mode_failed_run_and_lineage_guards(completed, settings, tmp_path):
    directory, policy = completed
    review = make_review(completed, settings, tmp_path)
    with pytest.raises(ValueError, match="MODE_MISMATCH"):
        release_context(
            review,
            directory,
            policy,
            registry_path=settings["registry_path"],
            simulate=False,
        )
    data = _json(directory / "run.json")
    data["status"] = "failed"
    (directory / "run.json").write_text(json.dumps(data))
    with pytest.raises(ValueError, match="RUN_NOT_COMPLETED"):
        release_context(
            review,
            directory,
            policy,
            registry_path=settings["registry_path"],
            simulate=True,
        )
