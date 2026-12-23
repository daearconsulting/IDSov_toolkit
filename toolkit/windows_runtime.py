"""Frozen-directory integrity and native runtime evidence; no approval semantics."""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import platform
import socket
import sys
from pathlib import Path, PurePosixPath

MANIFEST = "app-manifest.json"


def sha(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def read_manifest(path):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate application manifest key")
            result[key] = value
        return result

    return json.loads(Path(path).read_text("utf-8"), object_pairs_hook=pairs)


def safe_member(name):
    if not isinstance(name, str) or not name or len(name) > 240:
        raise ValueError("Unsafe application member")
    path = PurePosixPath(name)
    if path.is_absolute() or any(c in name for c in '\\:<>"|?*'):
        raise ValueError("Unsafe application member")
    for part in name.split("/"):
        if (
            part in {"", ".", ".."}
            or part.endswith((".", " "))
            or any(ord(c) < 32 for c in part)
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
            raise ValueError("Unsafe application member")
    return path


def verify_app(root):
    """Hashes provide integrity relative to a trusted manifest, not authenticity."""
    root = Path(root).resolve(strict=True)
    data = read_manifest(root / MANIFEST)
    if (
        set(data)
        != {
            "schema_version",
            "python",
            "source",
            "members",
            "independent_human_review",
            "simulation_only",
        }
        or data["schema_version"] != "idsov-windows-app-v1"
        or data["python"] != "3.12.12"
        or data["simulation_only"] is not True
        or data["independent_human_review"] != "not_performed"
        or not isinstance(data["members"], dict)
        or not data["members"]
    ):
        raise ValueError("Unsupported application manifest")
    folded = set()
    for name, value in data["members"].items():
        safe_member(name)
        if (
            name == MANIFEST
            or name.casefold() in folded
            or not isinstance(value, str)
            or len(value) != 64
            or any(c not in "0123456789abcdef" for c in value)
        ):
            raise ValueError("Invalid application inventory")
        folded.add(name.casefold())
    files = list(root.rglob("*"))
    if any(
        p.is_symlink()
        or (os.name == "nt" and getattr(p.stat(), "st_file_attributes", 0) & 0x400)
        for p in files
    ):
        raise ValueError("Application links/reparse points prohibited")
    actual = {p.relative_to(root).as_posix() for p in files if p.is_file()}
    if actual != set(data["members"]) | {MANIFEST}:
        raise ValueError("Unexpected or missing application file")
    for name, expected in data["members"].items():
        if sha(root / name) != expected:
            raise ValueError(f"Application digest mismatch: {name}")
    return data


def frozen_identity():
    root = Path(sys.executable).resolve().parent
    manifest = verify_app(root)
    # This binds executable bytecode, DLLs, metadata, assets and source inventory,
    # not merely the optional .py copies bundled for provenance and AGPL access.
    inventory = json.dumps(manifest, sort_keys=True, separators=(",", ":"))
    return {
        "kind": "frozen_directory",
        "source_digest": hashlib.sha256(inventory.encode()).hexdigest(),
        "sources": manifest["source"]["toolkit_sources"],
        "application_manifest_sha256": sha(root / MANIFEST),
        "commit": manifest["source"]["commit"],
        "dirty": manifest["source"]["dirty"],
    }


def token_evidence():
    """Reject filtered administrator tokens as well as elevated tokens."""
    if os.name != "nt":
        raise OSError("Windows token evidence unavailable")
    from ctypes import wintypes as w

    class Group(ctypes.Structure):
        _fields_ = [("sid", ctypes.c_void_p), ("attributes", w.DWORD)]

    class Groups(ctypes.Structure):
        _fields_ = [("count", w.DWORD), ("groups", Group * 1)]

    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = w.HANDLE
    advapi.OpenProcessToken.argtypes = [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]
    advapi.GetTokenInformation.argtypes = [
        w.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        w.DWORD,
        ctypes.POINTER(w.DWORD),
    ]
    advapi.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(w.LPWSTR)]
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    token = w.HANDLE()
    if not advapi.OpenProcessToken(kernel.GetCurrentProcess(), 8, ctypes.byref(token)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        size, elevated = w.DWORD(), w.DWORD()
        if not advapi.GetTokenInformation(
            token,
            20,
            ctypes.byref(elevated),
            ctypes.sizeof(elevated),
            ctypes.byref(size),
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        advapi.GetTokenInformation(token, 2, None, 0, ctypes.byref(size))
        buffer = ctypes.create_string_buffer(size.value)
        if not advapi.GetTokenInformation(token, 2, buffer, size, ctypes.byref(size)):
            raise ctypes.WinError(ctypes.get_last_error())
        count = ctypes.cast(buffer, ctypes.POINTER(w.DWORD)).contents.value
        groups = (Group * count).from_buffer(buffer, Groups.groups.offset)
        admin = False
        for group in groups:
            sid = w.LPWSTR()
            if not advapi.ConvertSidToStringSidW(group.sid, ctypes.byref(sid)):
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                admin |= sid.value == "S-1-5-32-544"
            finally:
                kernel.LocalFree(ctypes.cast(sid, ctypes.c_void_p))
        return {
            "elevated": bool(elevated.value),
            "administrator_sid_present": admin,
            "standard_user": not elevated.value and not admin,
        }
    finally:
        kernel.CloseHandle(token)


def runtime_evidence():
    if os.name != "nt" or not getattr(sys, "frozen", False):
        raise ValueError("A frozen Windows runtime is required")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetModuleFileNameW.argtypes = [
        ctypes.c_void_p,
        ctypes.c_wchar_p,
        ctypes.c_uint,
    ]
    buffer = ctypes.create_unicode_buffer(32768)
    if not kernel.GetModuleFileNameW(ctypes.pythonapi._handle, buffer, len(buffer)):
        raise ctypes.WinError(ctypes.get_last_error())
    root = Path(sys.executable).resolve().parent
    dll = Path(buffer.value).resolve(strict=True)
    if not dll.is_relative_to(root):
        raise ValueError("Python DLL escaped the packaged application")
    return {
        "frozen": True,
        "python": platform.python_version(),
        "python_dll": dll.relative_to(root).as_posix(),
        "executable": str(Path(sys.executable).resolve()),
        "windows": platform.platform(),
        "architecture": platform.machine(),
        "token": token_evidence(),
        "interfaces": socket.if_nameindex(),
        "network_isolation_verified": False,
        "independent_human_review": "not_performed",
    }
