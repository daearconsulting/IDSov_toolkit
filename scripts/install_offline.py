"""Install from a verified bundle into a new venv, using no index or resolver."""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import venv
from pathlib import Path

sys.dont_write_bytecode = True

if __package__:
    from .offline_common import verify_directory
else:
    from offline_common import verify_directory


def clean_environment(workspace):
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("PIP_", "PYTHON"))
    }
    env.update(
        PIP_NO_INDEX="1",
        PIP_DISABLE_PIP_VERSION_CHECK="1",
        PIP_CONFIG_FILE=os.devnull,
        MPLBACKEND="Agg",
        MPLCONFIGDIR=str(workspace / "matplotlib"),
        IPYTHONDIR=str(workspace / "ipython"),
        JUPYTER_CONFIG_DIR=str(workspace / "jupyter-config"),
        JUPYTER_RUNTIME_DIR=str(workspace / "jupyter-runtime"),
        XDG_CACHE_HOME=str(workspace / "cache"),
    )
    return env


def install(bundle, environment, logs):
    bundle = Path(bundle).resolve(strict=True)
    environment = Path(environment).absolute()
    logs = Path(logs).absolute()
    manifest = verify_directory(bundle)
    host = (
        "windows-x64"
        if sys.platform == "win32"
        else "linux-x64"
        if sys.platform == "linux"
        else None
    )
    if (
        platform.python_version() != manifest["python"]
        or host != manifest["target"]
        or platform.machine().lower() not in {"amd64", "x86_64"}
    ):
        raise ValueError("Interpreter/OS/architecture differs from the bundle target")
    if environment.exists() or environment.resolve().is_relative_to(bundle):
        raise ValueError("Choose a new environment outside the verified bundle")
    logs.mkdir(parents=True, exist_ok=True)
    venv.EnvBuilder(with_pip=True, system_site_packages=False).create(environment)
    python = environment / (
        "Scripts/python.exe" if sys.platform == "win32" else "bin/python"
    )
    env = clean_environment(logs)
    command = [
        str(python),
        "-I",
        "-m",
        "pip",
        "install",
        "--no-index",
        "--no-deps",
        "--no-cache-dir",
        "--only-binary=:all:",
        "--require-hashes",
        "--find-links",
        str(bundle / "wheelhouse"),
        "-r",
        str(bundle / "requirements.lock"),
    ]
    with (logs / "install.log").open("w", encoding="utf-8") as output:
        subprocess.run(
            command, check=True, env=env, stdout=output, stderr=subprocess.STDOUT
        )
        subprocess.run(
            [str(python), "-I", "-m", "pip", "check"],
            check=True,
            env=env,
            stdout=output,
            stderr=subprocess.STDOUT,
        )
    code = """import importlib.metadata as m,json,sys,toolkit
print(json.dumps({'python':sys.version.split()[0],'prefix':sys.prefix,
'package_file':toolkit.__file__,'version':toolkit.__version__,
'packages':{
d.metadata['Name'].lower().replace('_','-'):d.version for d in m.distributions()}}))"""
    details = json.loads(
        subprocess.check_output([str(python), "-I", "-c", code], env=env, text=True)
    )
    if (
        not Path(details["package_file"])
        .resolve()
        .is_relative_to(environment.resolve())
    ):
        raise ValueError("Toolkit import escaped the clean environment")
    if (
        details["version"] != manifest["version"]
        or details["python"] != manifest["python"]
    ):
        raise ValueError("Installed toolkit/interpreter version mismatch")
    lock = json.loads((bundle / "locks/dependencies.json").read_text())
    expected = {p["name"]: p["version"] for p in lock["packages"]}
    expected["tribal-data-sovereignty-toolkit"] = manifest["version"]
    if details["packages"] != expected:
        raise ValueError("Installed distributions differ from exact dependency lock")
    (logs / "installation.json").write_text(
        json.dumps(details, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    return python, details


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--environment", required=True, type=Path)
    parser.add_argument("--logs", required=True, type=Path)
    args = parser.parse_args()
    python, _ = install(args.bundle, args.environment, args.logs)
    print(json.dumps({"python": str(python), "installation": "verified_no_index"}))


if __name__ == "__main__":
    main()
