"""Local analysis, governed decisions and authorized packaging CLI."""

import argparse
import sqlite3
import sys
from pathlib import Path

import yaml

from toolkit.authorization import (
    AuthorityRegistry,
    check_authorization,
    execution_context,
    initialize_store,
    inspect_decision,
    load_registry,
    read_json,
    record_decision,
    update_registry,
)
from toolkit.contracts import Authorization, Policy, Run, canonical_json, digest
from toolkit.export import export_package, verify_package
from toolkit.readiness import diagnostic, preflight
from toolkit.release import ReleaseReview, release_context, request_release
from toolkit.runner import RunFailed, _json, _write, prepare, run, runtime_lock


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="idsov")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("preflight", "guided-demo"):
        command = commands.add_parser(
            name, help="Fictional operator readiness exercise"
        )
        command.add_argument("--assets-root", required=True, type=Path)
        command.add_argument("--workspace", type=Path, required=name == "guided-demo")
        command.add_argument("--lock", type=Path)
        command.add_argument("--simulate", action="store_true")
    lock = commands.add_parser(
        "environment-lock", help="Capture exact workflow versions"
    )
    lock.add_argument("--output", required=True, type=Path)
    inspect = commands.add_parser(
        "inspect-run", help="Inspect a local finalized record"
    )
    inspect.add_argument("--run", required=True, type=Path)
    verify = commands.add_parser("verify-package", help="Offline package integrity")
    verify.add_argument("package", type=Path)
    verify.add_argument("--request", type=Path)
    verify.add_argument("--sha256")
    verify.add_argument("--simulate", action="store_true")
    for name in (
        "export",
        "update-registry",
        "init-registry",
        "request-release",
        "record-decision",
        "check-decision",
        "inspect-decision",
    ):
        command = commands.add_parser(name)
        for flag in ("config", "policy", "registry"):
            command.add_argument(f"--{flag}", required=True, type=Path)
        command.add_argument("--simulate", action="store_true")
        if name in {"init-registry", "update-registry"}:
            command.add_argument("--definition", required=True, type=Path)
        elif name == "export":
            command.add_argument("--run", required=True, type=Path)
            command.add_argument("--request", required=True, type=Path)
            command.add_argument("--authorization", required=True, type=Path)
            command.add_argument("--destination", required=True, type=Path)
            command.add_argument("--metadata", type=Path)
        elif name == "request-release":
            command.add_argument("--run", required=True, type=Path)
            command.add_argument("--artifact", required=True, action="append")
            command.add_argument("--recipient", required=True, action="append")
            command.add_argument("--purpose", required=True)
            command.add_argument("--metadata", required=True, type=Path)
            command.add_argument("--condition", action="append", default=[])
            command.add_argument("--output", required=True, type=Path)
        elif name == "inspect-decision":
            command.add_argument("--id", required=True)
        else:
            scope = command.add_mutually_exclusive_group(required=True)
            scope.add_argument("--request", type=Path)
            scope.add_argument("--execution-scope", type=Path)
            command.add_argument("--run", type=Path)
            command.add_argument("--decision", required=True, type=Path)
    for name in ("validate", "execution-scope", "run"):
        command = commands.add_parser(name)
        for flag in ("workflow", "config", "policy", "input-root", "lock"):
            command.add_argument(f"--{flag}", required=True, type=Path)
        command.add_argument("--purpose", required=True)
        command.add_argument("--classification", required=True)
        command.add_argument("--simulate", action="store_true")
        command.add_argument("--registry", type=Path, required=name == "run")
        if name == "execution-scope":
            command.add_argument("--output", type=Path)
        if name == "run":
            command.add_argument("--authorization", required=True, type=Path)
            command.add_argument("--workspace", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command in {"preflight", "guided-demo"}:
            report = preflight(
                args.assets_root,
                simulate=args.simulate,
                workspace=args.workspace,
                lock=args.lock,
            )
            if args.command == "preflight" or not report["ready"]:
                print(canonical_json(report))
                return 0 if report["ready"] else 2
            from toolkit.demo import run_demo

            print(
                "Synthetic teaching exercise only; no real approval. "
                "Independent human review is pending.",
                file=sys.stderr,
            )

            def progress(code, message):
                print(f"[{code}] {message}", file=sys.stderr)

            result = run_demo(args.assets_root, args.workspace, progress=progress)
            print(canonical_json(result))
            return 0
        if args.command == "verify-package":
            review = (
                ReleaseReview.from_dict(read_json(args.request))
                if args.request
                else None
            )
            print(
                canonical_json(
                    verify_package(
                        args.package,
                        expected_review=review,
                        expected_sha256=args.sha256,
                        simulate=args.simulate,
                    )
                )
            )
            return 0
        if args.command == "export":
            print(
                canonical_json(
                    export_package(
                        run_dir=args.run,
                        request_path=args.request,
                        authorization_path=args.authorization,
                        policy_path=args.policy,
                        config_path=args.config,
                        registry_path=args.registry,
                        destination=args.destination,
                        simulate=args.simulate,
                        metadata_path=args.metadata,
                    )
                )
            )
            return 0
        if args.command == "environment-lock":
            if args.output.exists():
                raise ValueError("Refusing to overwrite an existing lock")
            _write(args.output, runtime_lock())
            print(canonical_json({"lock": str(args.output)}))
            return 0
        if args.command == "inspect-run":
            print(Run.from_dict(_json(args.run / "run.json")).to_json())
            return 0
        if args.command in {
            "init-registry",
            "update-registry",
            "request-release",
            "record-decision",
            "check-decision",
            "inspect-decision",
        }:
            policy = Policy.load(
                args.policy, config_path=args.config, operational=not args.simulate
            )
            if args.command in {"init-registry", "update-registry"}:
                registry = AuthorityRegistry.from_dict(read_json(args.definition))
                if (
                    registry.simulation != args.simulate
                    or registry.policy_digest != policy.content_digest
                ):
                    raise ValueError("Registry mode or policy binding mismatch")
                if args.command == "init-registry":
                    initialize_store(args.registry, registry)
                else:
                    update_registry(
                        args.registry, policy, registry, simulate=args.simulate
                    )
                load_registry(args.registry, policy, simulate=args.simulate)
                print(canonical_json({"registry": str(args.registry)}))
            elif args.command == "inspect-decision":
                load_registry(args.registry, policy, simulate=args.simulate)
                print(
                    canonical_json(
                        {
                            "record": inspect_decision(
                                args.registry, args.id
                            ).to_dict(),
                            "notice": "Recorded claim; evaluate its scope before use",
                        }
                    )
                )
            elif args.command == "request-release":
                review = request_release(
                    args.run,
                    policy,
                    artifact_ids=args.artifact,
                    recipients=args.recipient,
                    purpose=args.purpose,
                    metadata=read_json(args.metadata),
                    conditions=args.condition,
                    registry_path=args.registry,
                    simulate=args.simulate,
                    output=args.output,
                )
                print(
                    canonical_json(
                        {
                            "request": str(args.output),
                            "scope_digest": review.content_digest,
                        }
                    )
                )
            else:
                if args.request:
                    if args.run is None:
                        raise ValueError("Release decisions require --run")
                    review = ReleaseReview.from_dict(read_json(args.request))
                    context = release_context(
                        review,
                        args.run,
                        policy,
                        registry_path=args.registry,
                        simulate=args.simulate,
                    )
                else:
                    wrapper = read_json(args.execution_scope)
                    if wrapper["scope_digest"] != digest(wrapper["scope"]):
                        raise ValueError("Execution scope digest mismatch")
                    context = execution_context(wrapper["scope"])
                auth = Authorization.from_dict(read_json(args.decision))
                if args.command == "record-decision":
                    record_decision(
                        args.registry, policy, context, auth, simulate=args.simulate
                    )
                    print(canonical_json({"recorded": auth.authorization_id}))
                else:
                    result = check_authorization(
                        args.registry, policy, context, auth, simulate=args.simulate
                    )
                    print(canonical_json(result.to_dict()))
                    return 0 if result.allowed else 2
            return 0
        settings = dict(
            workflow_path=args.workflow,
            config_path=args.config,
            policy_path=args.policy,
            input_root=args.input_root,
            lock_path=args.lock,
            purpose=args.purpose,
            classification=args.classification,
            simulate=args.simulate,
            registry_path=args.registry,
        )
        if args.command == "run":
            authorization = Authorization.from_dict(_json(args.authorization))
            directory = run(
                workspace=args.workspace, authorization=authorization, **settings
            )
            print(
                canonical_json(
                    {
                        "run_dir": str(directory),
                        "simulation": True,
                        "publication_status": "pending",
                    }
                )
            )
        else:
            prepared = prepare(**settings)
            result = {"scope": prepared.scope, "scope_digest": digest(prepared.scope)}
            if args.command == "execution-scope" and args.output:
                if args.output.exists():
                    raise ValueError("Refusing to overwrite an existing scope")
                _write(args.output, result)
            print(canonical_json(result))
        return 0
    except RunFailed as error:
        print(diagnostic(error), file=sys.stderr)
        return 1
    except (
        ValueError,
        OSError,
        TypeError,
        KeyError,
        yaml.YAMLError,
        sqlite3.Error,
    ) as error:
        print(diagnostic(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
