"""Standard-library validation shared by offline build and installation scripts."""

from __future__ import annotations

import hashlib
import json
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_json(path):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result

    return json.loads(
        Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=pairs
    )


def safe_name(name):
    path = PurePosixPath(name)
    if (
        type(name) is not str
        or not name
        or "\\" in name
        or ":" in name
        or path.is_absolute()
        or any(p in {"", ".", ".."} for p in name.split("/"))
    ):
        raise ValueError("Unsafe bundle member path")
    for part in path.parts:
        if (
            not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._-]*", part)
            or part.endswith((".", " "))
            or part.split(".")[0].upper()
            in {
                "CON",
                "PRN",
                "AUX",
                "NUL",
                *[f"COM{i}" for i in range(1, 10)],
                *[f"LPT{i}" for i in range(1, 10)],
            }
        ):
            raise ValueError("Nonportable bundle member path")
    return path


def validate_manifest(manifest):
    fields = {"schema_version", "target", "python", "version", "source", "members"}
    if type(manifest) is not dict or set(manifest) != fields:
        raise ValueError("Invalid bundle manifest fields")
    if manifest["schema_version"] != "idsov-offline-bundle-v1":
        raise ValueError("Unsupported bundle version")
    if (
        manifest["target"] not in {"windows-x64", "linux-x64"}
        or manifest["python"] != "3.12.12"
    ):
        raise ValueError("Unsupported bundle target")
    if type(manifest["members"]) is not dict or not manifest["members"]:
        raise ValueError("Missing bundle members")
    folded = set()
    for name, value in manifest["members"].items():
        safe_name(name)
        if (
            name == "bundle_manifest.json"
            or name.casefold() in folded
            or type(value) is not str
            or len(value) != 64
            or any(c not in "0123456789abcdef" for c in value)
        ):
            raise ValueError("Invalid member digest or duplicate path")
        folded.add(name.casefold())
    return manifest


def verify_directory(root):
    root = Path(root).resolve(strict=True)
    manifest = validate_manifest(read_json(root / "bundle_manifest.json"))
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    if actual != set(manifest["members"]) | {"bundle_manifest.json"}:
        raise ValueError("Unexpected or missing bundle files")
    if any(p.is_symlink() for p in root.rglob("*")):
        raise ValueError("Bundle symlinks prohibited")
    for name, expected in manifest["members"].items():
        path = root / name
        if not path.resolve().is_relative_to(root) or sha(path) != expected:
            raise ValueError(f"Bundle digest mismatch: {name}")
    return manifest


def extract_bundle(archive_path, destination, expected_sha256=None):
    archive_path = Path(archive_path)
    if expected_sha256 is not None and sha(archive_path) != expected_sha256:
        raise ValueError("Bundle digest mismatch")
    if archive_path.stat().st_size > 1024**3:
        raise ValueError("Bundle size limit")
    with zipfile.ZipFile(archive_path) as archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if (
            len(infos) > 4096
            or len({n.casefold() for n in names}) != len(names)
            or sum(i.file_size for i in infos) > 2 * 1024**3
        ):
            raise ValueError("Bundle inventory/size limit")
        for info in infos:
            safe_name(info.filename)
            if (
                not stat.S_ISREG(info.external_attr >> 16)
                or info.flag_bits & 1
                or info.file_size > 512 * 1024**2
            ):
                raise ValueError("Unsupported bundle member")
        if (
            "bundle_manifest.json" not in names
            or archive.getinfo("bundle_manifest.json").file_size > 1024**2
        ):
            raise ValueError("Missing or oversized manifest")
        manifest = validate_manifest(json.loads(archive.read("bundle_manifest.json")))
        if set(names) != set(manifest["members"]) | {"bundle_manifest.json"}:
            raise ValueError("Unexpected or missing bundle members")
        destination = Path(destination).absolute()
        destination.mkdir(parents=False, exist_ok=False)
        for info in infos:
            target = destination / info.filename
            target.parent.mkdir(parents=True, exist_ok=True)
            h = hashlib.sha256()
            with archive.open(info) as source, target.open("xb") as output:
                for block in iter(lambda: source.read(1024 * 1024), b""):
                    output.write(block)
                    h.update(block)
            if (
                info.filename != "bundle_manifest.json"
                and h.hexdigest() != manifest["members"][info.filename]
            ):
                raise ValueError(f"Bundle digest mismatch: {info.filename}")
    verify_directory(destination)
    return manifest
