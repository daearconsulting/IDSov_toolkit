"""Produce a fictional release decision for an M2 classroom review envelope."""

import argparse
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from toolkit.authorization import read_json, write_new
from toolkit.contracts import Authorization
from toolkit.release import ReleaseReview


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--simulate", required=True, action="store_true")
    parser.add_argument(
        "--decision",
        choices=["approved", "denied", "revoked", "requires_review"],
        default="approved",
    )
    parser.add_argument("--supersedes")
    args = parser.parse_args()
    review = ReleaseReview.from_dict(read_json(args.request))
    if not review.request.simulation:
        parser.error("Fictional decisions require a simulated request")
    if args.decision == "revoked" and args.supersedes is None:
        parser.error("Revocation requires --supersedes")
    now = datetime.now(timezone.utc)
    auth = Authorization(
        "idsov-lifecycle-v1",
        "fictional-" + uuid.uuid4().hex,
        "release",
        "fictional_river_steward",
        "fictional_data_steward",
        "simulation:teaching_river",
        "fictional:classroom-release-review-not-real-permission",
        review.content_digest,
        args.decision,
        now.isoformat(),
        None if args.decision == "revoked" else (now + timedelta(hours=1)).isoformat(),
        args.supersedes,
        True,
    )
    write_new(args.output, auth.to_dict())
    print("SIMULATED candidate decision; it must be validated and recorded before use.")


if __name__ == "__main__":
    main()
