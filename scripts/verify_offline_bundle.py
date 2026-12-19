"""Verify, install and independently reproduce an offline bundle in a new workspace."""

import argparse
import json
import os
import socket
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True

if __package__:
    from .install_offline import clean_environment, install
else:
    from install_offline import clean_environment, install
if __package__:
    from .offline_common import extract_bundle, sha
else:
    from offline_common import extract_bundle, sha


def network_evidence():
    if sys.platform == "linux":
        # sysfs can retain its mount's host-netns view after unshare --net.
        # The socket API queries interfaces in this process's actual namespace.
        names = sorted(name for _, name in socket.if_nameindex())
        return {
            "verified": names == ["lo"],
            "interfaces": names,
            "interface_source": "socket.if_nameindex",
            "network_namespace": os.readlink("/proc/self/ns/net"),
        }
    return {
        "verified": False,
        "reason": "OS network namespace evidence unavailable on this host",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--require-os-isolation", action="store_true")
    args = parser.parse_args()
    evidence = network_evidence()
    if args.require_os_isolation and not evidence["verified"]:
        parser.error("OS network isolation must be established before installation")
    args.work = args.work.absolute()
    args.work.mkdir(parents=False, exist_ok=False)
    root = args.work / "bundle"
    manifest = extract_bundle(args.bundle, root, args.sha256)
    python, installation = install(root, args.work / "venv", args.work / "logs")
    output = subprocess.check_output(
        [
            str(python),
            "-I",
            str(root / "scripts/reproduce_offline.py"),
            "--assets",
            str(root / "demo"),
            "--workspace",
            str(args.work / "reproduction"),
        ],
        text=True,
        env=clean_environment(args.work / "logs"),
        cwd=args.work,
    )
    result = json.loads(output)
    # Execute lesson 12 with a fresh kernel using this same isolated environment.
    notebook_code = """import nbformat,sys
from nbclient import NotebookClient
from jupyter_client import KernelManager
from pathlib import Path
p=Path(sys.argv[1]); n=nbformat.read(p,as_version=4)
km=KernelManager(kernel_name='python3')
km.kernel_spec.argv=[sys.executable,'-m','ipykernel_launcher','-f','{connection_file}']
try:
    NotebookClient(n,km=km,timeout=180,resources={'metadata':{'path':str(p.parent)}}).execute()
finally:
    if km.has_kernel: km.shutdown_kernel(now=True)
print('Lesson 12 executed without saving outputs')"""
    notebook = root / "demo/Notebooks/12_local_analysis_authorized_export.ipynb"
    notebook_env = clean_environment(args.work / "logs")
    notebook_env["IDSOV_LESSON12_OUTPUT"] = str(args.work / "lesson12")
    subprocess.run(
        [str(python), "-I", "-c", notebook_code, str(notebook)],
        check=True,
        env=notebook_env,
        cwd=args.work,
    )
    final = {
        "schema_version": "idsov-offline-verification-v1",
        "status": "passed",
        "target": manifest["target"],
        "bundle_sha256": sha(args.bundle),
        "version": manifest["version"],
        "network": evidence,
        "installation": "no_index_no_deps_hash_locked_clean_venv",
        "lesson_12": "passed",
        "reproduction": result,
        "independent_human_review": "not_performed",
    }
    (args.work / "verification-report.json").write_text(
        json.dumps(final, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(final, sort_keys=True))


if __name__ == "__main__":
    main()
