"""Deterministic governance outcomes. An indicative audit score is never input."""

from dataclasses import dataclass

from toolkit.contracts import Policy


@dataclass(frozen=True)
class Evaluation:
    outcome: str
    reason: str

    @property
    def allowed(self):
        return self.outcome == "allow"

    def to_dict(self):
        return {"outcome": self.outcome, "reason": self.reason}


def evaluate_policy(
    policy: Policy,
    *,
    action: str,
    purpose: str,
    classifications: list[str],
    recipients: list[str],
    conditions: list[str],
    simulation: bool,
) -> Evaluation:
    policy.validate()
    if type(simulation) is not bool or simulation != policy.simulation:
        return Evaluation("deny", "MODE_MISMATCH")
    if action not in {"execute", "release"}:
        return Evaluation("deny", "UNKNOWN_ACTION")
    if purpose not in policy.purposes:
        return Evaluation("deny", "PURPOSE_DENIED")
    if not classifications or not set(classifications) <= set(policy.classifications):
        return Evaluation("deny", "CLASSIFICATION_DENIED")
    if action == "release":
        if not recipients or not set(recipients) <= set(policy.recipients):
            return Evaluation("deny", "RECIPIENT_DENIED")
        if policy.release_review == "deny":
            return Evaluation("deny", "RELEASE_DENIED")
        if policy.release_review == "requires_review":
            return Evaluation("requires_review", "GOVERNANCE_UNRESOLVED")
    if conditions:
        return Evaluation("requires_review", "UNSUPPORTED_CONDITIONS")
    return Evaluation("allow", "POLICY_SCOPE_PERMITTED")
