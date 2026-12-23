"""Read-only checks for the explicitly fictional operator exercise."""

from pathlib import Path

import yaml

from toolkit.authorization import AuthorityRegistry, read_json
from toolkit.contracts import Policy, file_digest
from toolkit.runner import runtime_lock
from toolkit.sovereignty import NationConfig
from toolkit.workflows import SYNTHETIC_PDSI_SHA256, load_workflow


def preflight(assets_root, *, simulate=False, workspace=None, lock=None):
    """Inspect local prerequisites without creating files or granting authority."""
    checks = []

    def check(code, operation, remedy):
        try:
            operation()
        except (ValueError, OSError, TypeError, KeyError, yaml.YAMLError) as error:
            checks.append(
                dict(code=code, passed=False, detail=str(error), remedy=remedy)
            )
        else:
            checks.append(dict(code=code, passed=True))

    def require(condition, message):
        if not condition:
            raise ValueError(message)

    check(
        "SIMULATION_REQUIRED",
        lambda: require(simulate is True, "This exercise requires explicit --simulate"),
        "Use --simulate only for the fictional teaching exercise.",
    )
    # Do not inspect user-selected assets before explicit simulation consent.
    if simulate is True:
        root = Path(assets_root).absolute()

        def assets():
            inventory = read_json(root / "locks/demo-assets.json")
            require(isinstance(inventory, dict), "Asset inventory must be an object")
            require(
                inventory["schema_version"] == "idsov-demo-assets-v1"
                and inventory["simulation"] is True,
                "Unsupported teaching asset inventory",
            )
            required = {
                "config/policies/teaching_river.yaml",
                "config/policies/teaching_mountain.yaml",
                "config/teaching_example.yaml",
                "config/teaching_second_nation.yaml",
                "config/registries/teaching_river.json",
                "config/registries/teaching_mountain.json",
                "examples/data/synthetic_pdsi.csv",
                "examples/workflows/drought_summary.yaml",
                "examples/workflows/runtime-lock.json",
                "examples/expected/drought_summary/annual.csv",
                "examples/expected/drought_summary/coverage.csv",
                "examples/expected/drought_summary/reference.py",
            }
            require(
                isinstance(inventory["members"], dict)
                and set(inventory["members"]) == required,
                "Teaching asset inventory is incomplete or unsupported",
            )
            for name, expected in inventory["members"].items():
                path = (root / name).resolve(strict=True)
                require(
                    path.is_relative_to(root.resolve()), "Asset path leaves assets root"
                )
                require(file_digest(path) == expected, f"Asset changed: {name}")
            require(
                file_digest(root / "examples/data/synthetic_pdsi.csv")
                == SYNTHETIC_PDSI_SHA256,
                "Synthetic fixture differs",
            )
            load_workflow(root / "examples/workflows/drought_summary.yaml")
            for policy, config in [
                ("teaching_river", "teaching_example"),
                ("teaching_mountain", "teaching_second_nation"),
            ]:
                config_path = root / f"config/{config}.yaml"
                loaded = Policy.load(
                    root / f"config/policies/{policy}.yaml", config_path=config_path
                )
                require(
                    loaded.simulation is True
                    and NationConfig.from_yaml(config_path).teaching is True,
                    "Fictional teaching policy required",
                )
                registry = AuthorityRegistry.from_dict(
                    read_json(root / f"config/registries/{policy}.json")
                )
                require(registry.simulation is True, "Fictional registry required")

        check(
            "TEACHING_ASSETS",
            assets,
            "Restore the unchanged teaching assets from a verified bundle.",
        )

        def runtime():
            actual = runtime_lock()
            require(
                all(actual["packages"].values()), "Workflow dependencies are missing"
            )
            if lock is not None:
                require(read_json(lock) == actual, "Runtime differs from supplied lock")

        check(
            "WORKFLOW_RUNTIME",
            runtime,
            "Use the documented offline environment and its matching runtime lock.",
        )
        if workspace is not None:

            def destination():
                path = Path(workspace).absolute()
                require(
                    not path.exists() and not path.is_symlink(),
                    "Workspace already exists; no overwrite or resume is allowed",
                )
                require(path.parent.is_dir(), "Workspace parent must already exist")

            check(
                "NEW_WORKSPACE",
                destination,
                "Choose a new workspace under an existing writable local directory.",
            )
    return {
        "schema_version": "idsov-preflight-v1",
        "simulation": simulate is True,
        "ready": all(item["passed"] for item in checks),
        "checks": checks,
        "runtime_lock_checked": lock is not None and simulate is True,
        "authorization_granted": False,
        "network_isolation_verified": False,
        "independent_human_review": "not_performed",
        "limits": (
            "Read-only prerequisite checks; writes and native imports may still fail."
        ),
    }


def diagnostic(error):
    """Actionable categories, preserving the original authority reason text."""
    reason = str(error)
    if any(word in reason for word in ("EXPIRED", "SUPERSEDED", "REVOKED")):
        code, remedy = (
            "AUTHORITY_NOT_CURRENT",
            "Return to the steward for a current scoped decision; "
            "do not reuse or edit approval records.",
        )
    elif "UNRECORDED" in reason:
        code, remedy = (
            "AUTHORIZATION_NOT_RECORDED",
            "Have the steward validate and record the scoped decision before retrying.",
        )
    elif isinstance(error, FileExistsError):
        code, remedy = (
            "DESTINATION_EXISTS",
            "Choose a new destination; preserve existing evidence.",
        )
    elif isinstance(error, FileNotFoundError):
        code, remedy = (
            "LOCAL_FILE_MISSING",
            "Check explicit paths and the offline asset inventory.",
        )
    elif isinstance(error, PermissionError):
        code, remedy = (
            "LOCAL_ACCESS_DENIED",
            "Ask the local steward to check provisioning and permissions.",
        )
    else:
        code, remedy = (
            "VALIDATION_FAILED",
            "Check the reason and the operator readiness guide; do not bypass checks.",
        )
    return f"idsov: [{code}] {error}\nNext step: {remedy}"
