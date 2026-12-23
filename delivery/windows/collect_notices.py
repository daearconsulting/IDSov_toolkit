"""Collect installed wheel notices and origin-matched base-runtime notices."""

import importlib.metadata as metadata
import json
import shutil
import sys
from pathlib import Path

app, origins = map(Path, sys.argv[1:])
index = []
for dist in metadata.distributions():
    name = dist.metadata["Name"]
    copied = []
    for file in dist.files or []:
        if "license" not in str(file).lower() and "copying" not in str(file).lower():
            continue
        source = Path(dist.locate_file(file)).resolve()
        if not source.is_file() or not source.is_relative_to(Path(sys.prefix)):
            continue
        target = app/"notices/wheels"/name/(str(len(copied)) + "-" + source.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        copied.append(target.relative_to(app).as_posix())
    index.append(
        {
            "name": name,
            "version": dist.version,
            "license": dist.metadata.get("License-Expression")
            or dist.metadata.get("License")
            or "See included notices",
            "files": copied,
        }
    )

# DLL origins are analysis evidence only. Match only binaries
# taken from the base conda interpreter; site-packages come from the locked wheels.
base = Path(sys.base_prefix).resolve()
used = set()
for _, source, _ in json.loads(origins.read_text()):
    path = Path(source).resolve()
    if path.is_relative_to(base):
        used.add(path.relative_to(base).as_posix().lower())
matched = set()
for path in sorted((base/"conda-meta").glob("*.json")):
    record = json.loads(path.read_text())
    matches = used & {p.lower() for p in record.get("files", [])}
    if not matches:
        continue
    matched |= matches
    source = record.get("link", {}).get("source")
    licenses = Path(source)/"info/licenses" if source else None
    copied = []
    for file in sorted(licenses.rglob("*")) if licenses and licenses.exists() else []:
        if file.is_file():
            target = app / "notices/base"/record["name"] / file.relative_to(licenses)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, target)
            copied.append(target.relative_to(app).as_posix())
    if not copied and record.get("license") != "Public-Domain":
        raise ValueError(f"Missing base-runtime notice: {record['name']}")
    index.append(
        {
            "name": record["name"],
            "version": record["version"],
            "build": record["build"],
            "license": record.get("license"),
            "files": copied,
            "binary_members": sorted(matches),
        }
    )
if used - matched:
    raise ValueError("Unattributed base runtime binaries; review distribution notices")
(app/"notices/index.json").write_text(json.dumps(index, indent=2) + "\n")
