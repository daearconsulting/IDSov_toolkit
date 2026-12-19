"""Create a visibly fictional M1 execution record, never a real authorization."""

import argparse
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from toolkit.contracts import Authorization, digest
from toolkit.runner import _json, _write


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--simulate", required=True, action="store_true")
    parser.add_argument("--supersedes")
    args = parser.parse_args()
    wrapper = _json(args.scope)
    scope = wrapper["scope"]
    if (
        scope.get("schema_version") != "idsov-execution-scope-v2"
        or scope.get("simulation") is not True
        or scope.get("synthetic") is not True
        or wrapper["scope_digest"] != digest(scope)
    ):
        parser.error("Requires an intact synthetic simulation execution scope")
    if args.output.exists():
        parser.error("Refusing to overwrite an existing decision")
    now = datetime.now(timezone.utc)
    authorization = Authorization(
        "idsov-lifecycle-v1",
        "fictional-" + uuid.uuid4().hex,
        "execute",
        "fictional_river_steward",
        "fictional_data_steward",
        "simulation:teaching_river",
        "fictional:classroom-exercise-not-real-approval",
        wrapper["scope_digest"],
        "approved",
        now.isoformat(),
        (now + timedelta(hours=1)).isoformat(),
        args.supersedes,
        True,
    )
    _write(args.output, authorization.to_dict())
    print("SIMULATED execution record only; no research or release permission granted.")


if __name__ == "__main__":
    main()
