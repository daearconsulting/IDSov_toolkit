"""Local synthetic execution with M2 recorded authority and revocation checks."""

from __future__ import annotations

import hashlib
import importlib.metadata as metadata
import json
import platform
import subprocess
import sys
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from toolkit.authorization import check_authorization, execution_context
from toolkit.contracts import (
    SCHEMA_VERSION,
    Artifact,
    Authorization,
    Policy,
    Run,
    Workflow,
    canonical_json,
    digest,
    file_digest,
)
from toolkit.sovereignty import NationConfig
from toolkit.workflows import REGISTRY, SYNTHETIC_PDSI_SHA256, load_workflow

RUNTIME_PACKAGES = (
    "numpy",
    "pandas",
    "PyYAML",
    "requests",
    "python-dateutil",
    "pytz",
    "tzdata",
    "six",
    "certifi",
    "charset-normalizer",
    "idna",
    "urllib3",
)


def runtime_lock() -> dict:
    """Exact versions for the workflow dependency closure, not an installer lock."""

    def version(name):
        try:
            return metadata.version(name)
        except metadata.PackageNotFoundError:
            return None

    return {
        "schema_version": "idsov-runtime-lock-v1",
        "python": platform.python_version(),
        "packages": {name: version(name) for name in RUNTIME_PACKAGES},
    }


def code_identity() -> dict:
    if getattr(sys, "frozen", False):
        from toolkit.windows_runtime import frozen_identity

        return frozen_identity()
    directory = Path(__file__).resolve().parent
    sources = {
        p.relative_to(directory).as_posix(): digest(p.read_text("utf-8-sig"))
        for p in sorted(directory.rglob("*.py"))
    }
    result = {
        "kind": "source_snapshot",
        "sources": sources,
        "source_digest": digest(sources),
        "commit": None,
        "dirty": None,
    }
    root = directory.parent
    if (root / ".git").exists():
        try:

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(root), *args],
                    stderr=subprocess.DEVNULL,
                    text=True,
                    encoding="utf-8",
                    timeout=10,
                ).strip()

            result.update(
                commit=git("rev-parse", "HEAD"),
                dirty=bool(git("status", "--porcelain")),
            )
        except (OSError, subprocess.SubprocessError):
            # Unknown identity state is explicit; source contents are still bound.
            pass
    else:
        try:
            dist = metadata.distribution("tribal-data-sovereignty-toolkit")
            record = dist.read_text("RECORD")
            result.update(
                distribution_version=dist.version,
                build_record_digest=digest(record) if record else None,
            )
        except metadata.PackageNotFoundError:
            pass
    return result


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write(path: Path, data: dict) -> None:
    path.write_bytes((canonical_json(data) + "\n").encode("utf-8"))


def _json(path: str | Path) -> dict:
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result

    return json.loads(Path(path).read_text("utf-8-sig"), object_pairs_hook=pairs)


@dataclass(frozen=True)
class Prepared:
    workflow: Workflow
    policy: Policy
    input_path: Path
    lock_path: Path
    config_path: Path
    policy_path: Path
    workflow_path: Path
    scope: dict
    code: dict
    environment: dict
    registry_path: Path | None


def prepare(
    *,
    workflow_path: str | Path,
    config_path: str | Path,
    policy_path: str | Path,
    input_root: str | Path,
    lock_path: str | Path,
    purpose: str,
    classification: str,
    simulate: bool = False,
    registry_path: str | Path | None = None,
) -> Prepared:
    """Read-only preflight. The reviewed drought reference remains synthetic-only."""
    if simulate is not True:
        raise ValueError("M1 is simulation-only; pass --simulate for fictional data")
    policy = Policy.load(policy_path, config_path=config_path)
    if (
        not policy.simulation
        or NationConfig.from_yaml(config_path).teaching is not True
    ):
        raise ValueError("M1 requires a fictional simulation policy")
    workflow = load_workflow(workflow_path)
    if purpose not in policy.purposes or classification not in policy.classifications:
        raise ValueError("Purpose or classification is outside policy scope")
    root = Path(input_root).resolve(strict=True)
    input_path = (root / workflow.inputs[0]).resolve(strict=True)
    if not input_path.is_relative_to(root) or not input_path.is_file():
        raise ValueError("Input must be a local file within input-root")
    input_digest = file_digest(input_path)
    if input_digest != SYNTHETIC_PDSI_SHA256:
        raise ValueError("M1 accepts only the bundled synthetic fixture bytes")
    lock_path = Path(lock_path).resolve(strict=True)
    lock = _json(lock_path)
    actual = runtime_lock()
    if lock != actual:
        raise ValueError("Runtime differs from exact workflow dependency lock")
    code = code_identity()
    environment = {
        "lock": actual,
        "platform": platform.platform(),
        "implementation": platform.python_implementation(),
        "executable": sys.executable,
    }
    scope = {
        "schema_version": "idsov-execution-scope-v2",
        "artifact_ids": [Path(name).stem for name in workflow.outputs],
        "action": "execute",
        "workflow_digest": workflow.content_digest,
        "policy_digest": policy.content_digest,
        "input_digests": {"input": input_digest},
        "code_digest": code["source_digest"],
        "environment_digest": file_digest(lock_path),
        "parameters": workflow.parameters,
        "purpose": purpose,
        "classification": classification,
        "synthetic": True,
        "simulation": True,
    }
    return Prepared(
        workflow,
        policy,
        input_path,
        lock_path,
        Path(config_path),
        Path(policy_path),
        Path(workflow_path),
        scope,
        code,
        environment,
        Path(registry_path) if registry_path is not None else None,
    )


def check_execution(prepared: Prepared, authorization: Authorization | None) -> None:
    if authorization is None:
        raise ValueError("Explicit simulated execution authorization is required")
    if prepared.registry_path is None:
        raise ValueError("Explicit local authority registry is required")
    result = check_authorization(
        prepared.registry_path,
        prepared.policy,
        execution_context(prepared.scope),
        authorization,
        simulate=True,
    )
    if not result.allowed:
        raise ValueError(result.reason)


class RunFailed(RuntimeError):
    def __init__(self, run_dir: Path):
        self.run_dir = run_dir
        super().__init__(f"Local analysis failed; inspect {run_dir / 'failure.json'}")


def run(
    *, workspace: str | Path, authorization: Authorization | None = None, **settings
) -> Path:
    """Always perform fresh preflight; callers cannot inject a prepared scope."""
    prepared = prepare(**settings)
    check_execution(prepared, authorization)
    # No directory or candidate outputs are created before the execution gate.
    scope = prepared.scope
    run_id = "run-" + uuid.uuid4().hex
    run_dir = Path(workspace).resolve() / run_id
    if (
        run_dir.parent == prepared.input_path.parent
        or prepared.input_path.is_relative_to(run_dir.parent)
    ):
        raise ValueError("Workspace must be separate from the input directory")
    run_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
    started = _utc()
    artifacts = []
    try:
        _write(run_dir / "execution_scope.json", scope)
        _write(run_dir / "authorization.json", authorization.to_dict())
        _write(run_dir / "workflow.json", prepared.workflow.to_dict())
        _write(run_dir / "policy.json", prepared.policy.to_dict())
        _write(run_dir / "code_identity.json", prepared.code)
        _write(run_dir / "environment.json", prepared.environment)
        # Stage bytes, never analyze a mutable original file.
        snapshot = prepared.input_path.read_bytes()
        if hashlib.sha256(snapshot).hexdigest() != scope["input_digests"]["input"]:
            raise ValueError("Input changed before staging")
        input_dir = run_dir / "inputs"
        input_dir.mkdir()
        snapshot_path = input_dir / "observations.csv"
        snapshot_path.write_bytes(snapshot)
        output_dir = run_dir / "results"
        output_dir.mkdir()
        REGISTRY[prepared.workflow.entry_point](
            snapshot_path, output_dir, prepared.workflow
        )
        if {p.name for p in output_dir.iterdir()} != set(prepared.workflow.outputs):
            raise ValueError("Workflow output inventory mismatch")
        for name in prepared.workflow.outputs:
            path = output_dir / name
            if not path.is_file() or path.is_symlink():
                raise ValueError("Unexpected output type")
            artifacts.append(
                Artifact(
                    SCHEMA_VERSION,
                    path.stem,
                    "text/csv",
                    file_digest(path),
                    path.stat().st_size,
                    f"results/{name}",
                    ["input"],
                    scope["classification"],
                    "pending",
                )
            )
        if (
            file_digest(prepared.input_path) != scope["input_digests"]["input"]
            or file_digest(snapshot_path) != scope["input_digests"]["input"]
        ):
            raise ValueError("Input changed during execution")
        if file_digest(prepared.lock_path) != scope["environment_digest"]:
            raise ValueError("Environment lock changed during execution")
        if file_digest(prepared.config_path) != prepared.policy.nation_config_digest:
            raise ValueError("Nation configuration changed during execution")
        if runtime_lock() != prepared.environment["lock"]:
            raise ValueError("Runtime changed during execution")
        current_policy = Policy.load(
            prepared.policy_path, config_path=prepared.config_path
        )
        if current_policy.content_digest != scope["policy_digest"]:
            raise ValueError("Policy changed during execution")
        if (
            load_workflow(prepared.workflow_path).content_digest
            != scope["workflow_digest"]
        ):
            raise ValueError("Workflow changed during execution")
        if code_identity()["source_digest"] != scope["code_digest"]:
            raise ValueError("Workflow code changed during execution")
        check_execution(prepared, authorization)
        status = "completed"
    except (Exception, KeyboardInterrupt) as error:
        status, artifacts = "failed", []
        _write(
            run_dir / "failure.json",
            {"type": type(error).__name__, "message": str(error)},
        )
    record = Run(
        SCHEMA_VERSION,
        run_id,
        status,
        started,
        _utc(),
        scope["input_digests"],
        scope["workflow_digest"],
        scope["code_digest"],
        scope["environment_digest"],
        scope["parameters"],
        scope["policy_digest"],
        artifacts,
        True,
        True,
    )
    _write(run_dir / "run.json", record.to_dict())
    if status == "failed":
        raise RunFailed(run_dir)
    return run_dir
