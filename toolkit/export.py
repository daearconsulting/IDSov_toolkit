"""Exact allowlisted ZIP snapshots and offline content verification (M3)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import struct
import tempfile
import uuid
import zipfile
from contextlib import contextmanager
from pathlib import Path

from toolkit.authorization import (
    _is_link,
    check_authorization,
    check_publication_claims,
    execution_context,
    principal,
    read_json,
    store_transaction,
)
from toolkit.contracts import (
    SCHEMA_VERSION,
    Authorization,
    ExportManifest,
    Policy,
    Run,
    _hash,
    canonical_json,
    file_digest,
)
from toolkit.release import ReleaseReview, _local_file, release_context

MAX_MEMBER = 64 * 1024 * 1024
MAX_TOTAL = 256 * 1024 * 1024
MAX_JSON = 1024 * 1024
MAX_MEMBERS = 128
FIXED_TIME = (1980, 1, 1, 0, 0, 0)


def _json_bytes(value) -> bytes:
    return (canonical_json(value) + "\n").encode("utf-8")


def _parse(data: bytes):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("DUPLICATE_PACKAGE_JSON_KEY")
            result[key] = value
        return result

    value = json.loads(data.decode("utf-8"), object_pairs_hook=pairs)
    if data != _json_bytes(value):
        raise ValueError("NONCANONICAL_PACKAGE_JSON")
    return value


def _portable_name(name: str):
    if (
        type(name) is not str
        or len(name) > 200
        or not name.isascii()
        or any(
            not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", part)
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
            for part in name.split("/")
        )
    ):
        raise ValueError("UNSAFE_PACKAGE_PATH")


def _artifact_name(artifact_id: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", artifact_id):
        raise ValueError("UNSUPPORTED_ARTIFACT_ID")
    name = f"artifacts/{artifact_id}.csv"
    _portable_name(name)
    return name


def _reference(review: ReleaseReview) -> str:
    return (
        "SIMULATED-" if review.request.simulation else "release-"
    ) + review.content_digest


def _expected_members(review: ReleaseReview) -> dict:
    return {
        _artifact_name(key): value
        for key, value in review.request.artifact_digests.items()
    } | {
        "metadata.json": hashlib.sha256(
            _json_bytes(review.request.metadata)
        ).hexdigest(),
    }


def _validate_manifest(
    manifest: ExportManifest, review: ReleaseReview | None, *, simulate: bool
):
    if type(simulate) is not bool or manifest.simulation != simulate:
        raise ValueError("MODE_MISMATCH")
    prefix = "SIMULATED-" if simulate else "release-"
    if manifest.release_reference != prefix + manifest.request_digest:
        raise ValueError("INVALID_RELEASE_REFERENCE")
    for name in manifest.members:
        _portable_name(name)
        if name != "metadata.json" and not re.fullmatch(
            r"artifacts/[A-Za-z0-9][A-Za-z0-9_-]{0,63}\.csv", name
        ):
            raise ValueError("UNEXPECTED_PACKAGE_MEMBER")
    if "metadata.json" not in manifest.members or len(manifest.members) < 2:
        raise ValueError("MISSING_PACKAGE_MEMBER")
    if review is not None:
        review.validate()
        if (
            manifest.request_digest != review.content_digest
            or manifest.members != _expected_members(review)
            or manifest.conditions != review.request.conditions
            or manifest.simulation != review.request.simulation
        ):
            raise ValueError("PACKAGE_REQUEST_MISMATCH")


def _verify_archive(
    path: Path, *, review: ReleaseReview | None, simulate: bool
) -> dict:
    initial = file_digest(path)
    with path.open("rb") as stream:
        stream.seek(0, 2)
        size = stream.tell()
        if size < 22 or size > MAX_TOTAL + 128 * 1024:
            raise ValueError("PACKAGE_SIZE_LIMIT")
        stream.seek(-22, 2)
        end = struct.unpack("<4s4H2LH", stream.read(22))
        if (
            end[0] != b"PK\x05\x06"
            or end[1:3] != (0, 0)
            or end[3] != end[4]
            or not 3 <= end[4] <= MAX_MEMBERS
            or end[5] > MAX_MEMBERS * (46 + 200)
            or end[7] != 0
            or end[5] + end[6] != size - 22
        ):
            raise ValueError("NONCANONICAL_ZIP_LAYOUT")
        with zipfile.ZipFile(stream) as archive:
            infos = archive.infolist()
            names = [info.filename for info in infos]
            if (
                not 3 <= len(infos) <= MAX_MEMBERS
                or names != sorted(names)
                or len({name.casefold() for name in names}) != len(names)
                or end[4] != len(infos)
                or archive.comment
            ):
                raise ValueError("DUPLICATE_OR_INVALID_PACKAGE_MEMBERS")
            total, offset = 0, 0
            for info in infos:
                _portable_name(info.filename)
                if (
                    info.file_size > MAX_MEMBER
                    or info.file_size < 0
                    or info.compress_type != zipfile.ZIP_STORED
                    or info.compress_size != info.file_size
                    or info.flag_bits != 0
                    or not stat.S_ISREG(info.external_attr >> 16)
                    or info.date_time != FIXED_TIME
                    or info.extra
                    or info.comment
                    or info.header_offset != offset
                ):
                    raise ValueError("UNSUPPORTED_ZIP_MEMBER")
                stream.seek(offset)
                header = struct.unpack("<4s5H3L2H", stream.read(30))
                if (
                    header[0] != b"PK\x03\x04"
                    or header[2:6] != (0, 0, 0, 33)
                    or header[6:9] != (info.CRC, info.file_size, info.file_size)
                    or header[9:] != (len(info.filename), 0)
                ):
                    raise ValueError("NONCANONICAL_ZIP_HEADER")
                if stream.read(len(info.filename)) != info.filename.encode("ascii"):
                    raise ValueError("ZIP_NAME_MISMATCH")
                offset += 30 + len(info.filename) + info.file_size
                total += info.file_size
            if (
                total > MAX_TOTAL
                or offset != end[6]
                or end[5] != sum(46 + len(name) for name in names)
            ):
                raise ValueError("NONCANONICAL_ZIP_LAYOUT")
            if "manifest.json" not in names:
                raise ValueError("MISSING_MANIFEST")
            for name in ("manifest.json", "metadata.json"):
                if name not in names or archive.getinfo(name).file_size > MAX_JSON:
                    raise ValueError("MISSING_OR_OVERSIZED_JSON")
            manifest = ExportManifest.from_dict(_parse(archive.read("manifest.json")))
            _validate_manifest(manifest, review, simulate=simulate)
            if set(names) != {"manifest.json", *manifest.members}:
                raise ValueError("UNEXPECTED_OR_MISSING_MEMBERS")
            for name, expected in manifest.members.items():
                hasher = hashlib.sha256()
                with archive.open(name) as member:
                    for chunk in iter(lambda: member.read(1024 * 1024), b""):
                        hasher.update(chunk)
                if hasher.hexdigest() != expected:
                    raise ValueError("PACKAGE_MEMBER_DIGEST_MISMATCH")
            metadata = _parse(archive.read("metadata.json"))
            if type(metadata) is not dict:
                raise ValueError("INVALID_PACKAGE_METADATA")
            if review is not None and metadata != review.request.metadata:
                raise ValueError("PACKAGE_METADATA_MISMATCH")
    if file_digest(path) != initial:
        raise ValueError("PACKAGE_CHANGED_DURING_VERIFICATION")
    return {
        "integrity": "valid",
        "sha256": initial,
        "simulation": manifest.simulation,
        "release_reference": manifest.release_reference,
        "request_bound": review is not None,
        "issuer_authenticated": False,
        "authorization_current": False,
    }


def verify_package(
    path: str | Path,
    *,
    expected_review: ReleaseReview | None = None,
    expected_sha256: str | None = None,
    simulate: bool = False,
) -> dict:
    """Check offline integrity, without authenticating issuer or live permission."""
    path = Path(path)
    if expected_sha256 is not None:
        _hash(expected_sha256)
    try:
        result = _verify_archive(path, review=expected_review, simulate=simulate)
        if expected_sha256 is not None and result["sha256"] != expected_sha256:
            raise ValueError("PACKAGE_DIGEST_MISMATCH")
        return result
    except (
        zipfile.BadZipFile,
        struct.error,
        UnicodeError,
        NotImplementedError,
        RecursionError,
    ) as error:
        raise ValueError("INVALID_PACKAGE") from error


def _preflight(
    *,
    run_dir,
    request_path,
    authorization_path,
    policy_path,
    config_path,
    registry_path,
    simulate,
    metadata_path=None,
):
    policy = Policy.load(policy_path, config_path=config_path, operational=not simulate)
    review = ReleaseReview.from_dict(read_json(request_path))
    auth = Authorization.from_dict(read_json(authorization_path))
    context = release_context(
        review, run_dir, policy, registry_path=registry_path, simulate=simulate
    )
    result = check_authorization(
        registry_path, policy, context, auth, simulate=simulate
    )
    if not result.allowed:
        raise ValueError(result.reason)
    if metadata_path is not None and _json_bytes(
        read_json(metadata_path)
    ) != _json_bytes(review.request.metadata):
        raise ValueError("METADATA_NOT_APPROVED")
    return policy, review, auth, context


def _write_archive(path: Path, files: dict[str, Path | bytes]):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, source in sorted(files.items()):
            info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o600) << 16
            with archive.open(info, "w") as member:
                if isinstance(source, bytes):
                    member.write(source)
                else:
                    with source.open("rb") as stream:
                        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                            member.write(chunk)
    with path.open("r+b") as stream:
        os.fsync(stream.fileno())


@contextmanager
def _private_staging(parent: Path):
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        sid = principal()
        if not re.fullmatch(r"S-1-[0-9-]+", sid):
            raise ValueError("INVALID_OS_PRINCIPAL")
        descriptor = ctypes.c_void_p()
        advapi = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        convert = advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW
        convert.argtypes = [
            wintypes.LPCWSTR,
            wintypes.DWORD,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.c_void_p,
        ]
        convert.restype = wintypes.BOOL

        class Attributes(ctypes.Structure):
            _fields_ = [
                ("length", wintypes.DWORD),
                ("descriptor", ctypes.c_void_p),
                ("inherit", wintypes.BOOL),
            ]

        create = kernel.CreateDirectoryW
        create.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(Attributes)]
        create.restype = wintypes.BOOL
        kernel.LocalFree.argtypes = [ctypes.c_void_p]
        kernel.LocalFree.restype = ctypes.c_void_p
        # Protected DACL, inherited only by this directory's children.
        sddl = f"D:P(A;OICI;FA;;;{sid})(A;OICI;FA;;;SY)"
        if not convert(sddl, 1, ctypes.byref(descriptor), None):
            raise ctypes.WinError(ctypes.get_last_error())
        folder = parent / (".idsov-export-" + uuid.uuid4().hex)
        try:
            attributes = Attributes(ctypes.sizeof(Attributes), descriptor, False)
            if not create(str(folder), ctypes.byref(attributes)):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            kernel.LocalFree(descriptor)
    else:
        folder = Path(tempfile.mkdtemp(prefix=".idsov-export-", dir=parent))
    try:
        yield folder
    finally:
        # Only remove the exact newly created child, never a replaced/reparsed path.
        if folder.resolve().parent != parent.resolve() or _is_link(folder):
            raise ValueError("STAGING_DIRECTORY_REPLACED")
        shutil.rmtree(folder)


def _publish(staged: Path, destination: Path):
    # Windows rename is atomic and refuses an existing destination. POSIX rename
    # overwrites, so use an atomic no-clobber hard link there instead.
    # Neither branch falls back to a partially visible copy.
    if os.name == "nt":
        os.rename(staged, destination)
    else:
        os.link(staged, destination)


def export_package(
    *,
    run_dir: str | Path,
    request_path: str | Path,
    authorization_path: str | Path,
    policy_path: str | Path,
    config_path: str | Path,
    registry_path: str | Path,
    destination: str | Path,
    simulate: bool = False,
    metadata_path: str | Path | None = None,
) -> dict:
    settings = dict(
        run_dir=run_dir,
        request_path=request_path,
        authorization_path=authorization_path,
        policy_path=policy_path,
        config_path=config_path,
        registry_path=registry_path,
        simulate=simulate,
        metadata_path=metadata_path,
    )
    _, review, _, _ = _preflight(**settings)
    destination = Path(destination).absolute()
    parent = destination.parent
    if not parent.is_dir() or any(_is_link(p) for p in [parent, *parent.parents]):
        raise ValueError("UNSAFE_OR_MISSING_DESTINATION_DIRECTORY")
    # Normalize dot/parent components only after checking the original ancestors.
    parent = parent.resolve(strict=True)
    destination = parent / destination.name
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Refusing to replace a package")
    root = Path(run_dir).resolve(strict=True)
    if destination.is_relative_to(root) or destination.is_relative_to(
        Path(registry_path).resolve()
    ):
        raise ValueError("DESTINATION_MUST_BE_SEPARATE")
    # Staging shares the destination filesystem, is private, and is always removed.
    with _private_staging(parent) as folder:
        files = {"metadata.json": _json_bytes(review.request.metadata)}
        run = Run.from_dict(read_json(_local_file(root, "run.json")))
        artifacts = {a.artifact_id: a for a in run.artifacts}
        members = _expected_members(review)
        for key, expected in review.request.artifact_digests.items():
            artifact = artifacts[key]
            if artifact.media_type != "text/csv" or artifact.size > MAX_MEMBER:
                raise ValueError("UNSUPPORTED_ARTIFACT_TYPE_OR_SIZE")
            name = _artifact_name(key)
            snapshot = folder / (key + ".csv")
            source = _local_file(root, artifact.private_path)
            hasher = hashlib.sha256()
            count = 0
            with source.open("rb") as incoming, snapshot.open("xb") as outgoing:
                for chunk in iter(lambda: incoming.read(1024 * 1024), b""):
                    count += len(chunk)
                    if count > MAX_MEMBER:
                        raise ValueError("ARTIFACT_SIZE_LIMIT")
                    hasher.update(chunk)
                    outgoing.write(chunk)
            if hasher.hexdigest() != expected or count != artifact.size:
                raise ValueError("ARTIFACT_CHANGED_DURING_STAGING")
            files[name] = snapshot
        manifest = ExportManifest(
            SCHEMA_VERSION,
            _reference(review),
            review.content_digest,
            members,
            review.request.conditions,
            simulate,
        )
        files["manifest.json"] = _json_bytes(manifest.to_dict())
        staged = folder / "package.zip"
        _write_archive(staged, files)
        verified = verify_package(staged, expected_review=review, simulate=simulate)
        with store_transaction(registry_path) as db:
            policy, current, auth, context = _preflight(**settings)
            if current.content_digest != review.content_digest:
                raise ValueError("REQUEST_CHANGED_DURING_EXPORT")
            # A second verification detects tampering with the private staged ZIP.
            verify_package(
                staged,
                expected_review=current,
                expected_sha256=verified["sha256"],
                simulate=simulate,
            )
            # Fresh clock checks follow all potentially lengthy byte verification.
            execution = Authorization.from_dict(read_json(root / "authorization.json"))
            execution_scope = execution_context(
                read_json(root / "execution_scope.json")
            )
            result = check_publication_claims(
                db,
                registry_path,
                policy,
                ((execution, execution_scope), (auth, context)),
                simulate=simulate,
            )
            if not result.allowed:
                raise ValueError(result.reason)
            _publish(staged, destination)
    return {
        "package": str(destination),
        "sha256": verified["sha256"],
        "simulation": simulate,
        "release_reference": manifest.release_reference,
    }
