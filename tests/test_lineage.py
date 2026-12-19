"""Additive lineage view preserves provenance teaching guards."""

from toolkit.contracts import Artifact, Run
from toolkit.provenance import run_lineage


def test_run_lineage_graph():
    h = "a" * 64
    record = Run(
        "idsov-lifecycle-v1",
        "run-1",
        "completed",
        "2026-01-01T00:00:00Z",
        "2026-01-01T00:01:00Z",
        {"input": h},
        h,
        h,
        h,
        {},
        h,
        [
            Artifact(
                "idsov-lifecycle-v1",
                "annual",
                "text/csv",
                h,
                1,
                "annual.csv",
                ["input"],
                "PUBLIC",
                "pending",
            )
        ],
        True,
        True,
    )
    graph = run_lineage(record)
    assert graph["artifacts"][0]["parents"] == ["input"]
    assert graph["artifacts"][0]["publication_status"] == "pending"
    assert graph["activity"]["policy_digest"] == h
