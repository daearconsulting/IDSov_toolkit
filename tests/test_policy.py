"""Deterministic policy rules independent of indicative audit scores."""

from pathlib import Path

from toolkit.contracts import Policy
from toolkit.policy import evaluate_policy

ROOT = Path(__file__).resolve().parents[1]


def test_two_fictional_profiles_and_fail_closed_conditions():
    values = dict(
        action="release",
        purpose="classroom_drought_summary",
        classifications=["PUBLIC"],
        recipients=["fictional_classroom_partner"],
        conditions=[],
        simulation=True,
    )
    river = Policy.load(
        ROOT / "config/policies/teaching_river.yaml",
        config_path=ROOT / "config/teaching_example.yaml",
    )
    mountain = Policy.load(
        ROOT / "config/policies/teaching_mountain.yaml",
        config_path=ROOT / "config/teaching_second_nation.yaml",
    )
    assert evaluate_policy(
        river, **values
    ).allowed  # Still requires a recorded approval.
    assert evaluate_policy(mountain, **values).outcome == "requires_review"
    for key, value, reason in [
        ("recipients", ["public"], "RECIPIENT_DENIED"),
        ("purpose", "unapproved", "PURPOSE_DENIED"),
        ("classifications", ["UNKNOWN"], "CLASSIFICATION_DENIED"),
        ("simulation", False, "MODE_MISMATCH"),
        ("conditions", ["Unimplemented exception"], "UNSUPPORTED_CONDITIONS"),
        ("action", "publish-directly", "UNKNOWN_ACTION"),
    ]:
        result = evaluate_policy(river, **dict(values, **{key: value}))
        assert result.reason == reason and not result.allowed
