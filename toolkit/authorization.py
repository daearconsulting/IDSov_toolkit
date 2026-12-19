"""Local registry and immutable SQLite decision history.

Operational trust rests on steward-controlled local OS accounts and storage.
No signature or remote identity authentication is implied.
"""

from __future__ import annotations

import json
import os
import sqlite3
import stat
import subprocess
import tempfile
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from toolkit.contracts import (
    Authorization,
    Contract,
    Policy,
    _choice,
    _hash,
    _time,
    canonical_json,
    digest,
)
from toolkit.policy import Evaluation, evaluate_policy


@dataclass(frozen=True)
class AuthorityGrant(Contract):
    authority_id: str
    role: str
    principal: str
    actions: list[str]
    purposes: list[str]
    recipients: list[str]
    artifact_ids: list[str]
    classifications: list[str]
    active: bool
    valid_from: str
    expires_utc: str | None

    def _validate(self):
        for values in (
            self.actions,
            self.purposes,
            self.recipients,
            self.artifact_ids,
            self.classifications,
        ):
            if not values or len(values) != len(set(values)):
                raise ValueError(
                    "Authority grant requires distinct nonempty scope lists"
                )
        for action in self.actions:
            _choice(action, {"execute", "release"})
        start = _time(self.valid_from)
        if self.expires_utc is not None and _time(self.expires_utc) <= start:
            raise ValueError("Authority expiry must follow its start")


@dataclass(frozen=True)
class AuthorityRegistry(Contract):
    registry_id: str
    policy_digest: str
    simulation: bool
    grants: list[AuthorityGrant]

    def _validate(self):
        _hash(self.policy_digest)
        ids = [g.authority_id for g in self.grants]
        if not ids or len(ids) != len(set(ids)):
            raise ValueError("Registry requires distinct authority IDs")


def read_json(path: str | Path):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result

    return json.loads(Path(path).read_text("utf-8-sig"), object_pairs_hook=pairs)


def write_new(path: str | Path, value: dict):
    """Create once; never silently replace a reviewed request or decision."""
    with Path(path).open("xb") as stream:
        stream.write((canonical_json(value) + "\n").encode("utf-8"))


def principal() -> str:
    if os.name == "posix":
        return f"uid:{os.getuid()}"
    code = "[System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value"
    exe = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
    return subprocess.check_output(
        [exe, "-NoProfile", "-NonInteractive", "-Command", code], text=True, timeout=15
    ).strip()


def _native_windows_acls(paths: list[Path]) -> list[dict]:
    """Read owner/DACL information directly; unsupported ACE types fail closed."""
    if os.name != "nt":
        raise OSError("Windows security APIs unavailable")
    import ctypes
    from ctypes import wintypes

    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    pointer = ctypes.c_void_p
    get_security = advapi.GetNamedSecurityInfoW
    get_security.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(pointer),
        ctypes.POINTER(pointer),
        ctypes.POINTER(pointer),
        ctypes.POINTER(pointer),
        ctypes.POINTER(pointer),
    ]
    get_security.restype = wintypes.DWORD
    get_ace = advapi.GetAce
    get_ace.argtypes = [pointer, wintypes.DWORD, ctypes.POINTER(pointer)]
    get_ace.restype = wintypes.BOOL
    convert_sid = advapi.ConvertSidToStringSidW
    convert_sid.argtypes = [pointer, ctypes.POINTER(wintypes.LPWSTR)]
    convert_sid.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [pointer]
    kernel.LocalFree.restype = pointer

    def sid_text(sid):
        text = wintypes.LPWSTR()
        if not convert_sid(sid, ctypes.byref(text)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            return text.value
        finally:
            kernel.LocalFree(ctypes.cast(text, pointer))

    rows = []
    for path in paths:
        owner, dacl, descriptor = pointer(), pointer(), pointer()
        status = get_security(
            str(path),
            1,
            0x00000005,
            ctypes.byref(owner),
            None,
            ctypes.byref(dacl),
            None,
            ctypes.byref(descriptor),
        )
        if status:
            raise ctypes.WinError(status)
        try:
            if not owner.value or not dacl.value:
                raise ValueError("Missing owner or unrestricted NULL DACL")
            count = ctypes.c_ushort.from_address(dacl.value + 4).value
            rules = []
            for index in range(count):
                ace = pointer()
                if not get_ace(dacl, index, ctypes.byref(ace)):
                    raise ctypes.WinError(ctypes.get_last_error())
                kind = ctypes.c_ubyte.from_address(ace.value).value
                flags = ctypes.c_ubyte.from_address(ace.value + 1).value
                size = ctypes.c_ushort.from_address(ace.value + 2).value
                if kind not in {0, 1} or size < 16:
                    raise ValueError("Unsupported or malformed access-control entry")
                sid = ace.value + 8
                subauthorities = ctypes.c_ubyte.from_address(sid + 1).value
                if 16 + 4 * subauthorities > size:
                    raise ValueError("Truncated SID in access-control entry")
                rights = ctypes.c_uint32.from_address(ace.value + 4).value
                if rights & 0x10000000:  # GENERIC_ALL -> FILE_ALL_ACCESS
                    rights |= 0x001F01FF
                if rights & 0x40000000:  # GENERIC_WRITE -> FILE_GENERIC_WRITE
                    rights |= 0x00120116
                rules.append(
                    {
                        "sid": sid_text(pointer(sid)),
                        "rights": rights,
                        "allow": kind == 0,
                        "inherit_only": bool(flags & 0x08),
                    }
                )
            rows.append({"owner": sid_text(owner), "rules": rules})
        finally:
            kernel.LocalFree(descriptor)
    return rows


def _windows_acls(paths: list[Path]) -> list[dict]:
    try:
        return _native_windows_acls(paths)
    except (OSError, ValueError) as error:
        raise ValueError("ACL_VERIFICATION_FAILED") from error


def _check_windows_acls(acls: list[dict], member_count: int):
    if len(acls) < member_count + 1:
        raise ValueError("ACL_VERIFICATION_FAILED")
    if acls[0]["owner"] in {
        "S-1-1-0",
        "S-1-5-11",
        "S-1-5-32-545",
        "S-1-5-32-546",
        "S-1-5-7",
    }:
        raise ValueError("UNPROTECTED_STORE_OWNER")
    trusted = {
        acls[0]["owner"],
        "S-1-5-18",
        "S-1-5-32-544",
        "S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464",
    }
    # Store members: WriteData/Append/attributes, Delete, DeleteChild, DAC, Owner.
    writes = 2 | 4 | 16 | 256 | 64 | 65536 | 262144 | 524288
    # Ancestors must not let unrelated principals remove/replace protected children.
    replacement = 64 | 65536 | 262144 | 524288
    for index, acl in enumerate(acls):
        if acl["owner"] not in trusted:
            raise ValueError("UNPROTECTED_STORE_OWNER")
        mask = writes if index <= member_count else replacement
        for rule in acl["rules"]:
            if (
                rule["allow"]
                and not rule["inherit_only"]
                and rule["rights"] & mask
                and rule["sid"] not in trusted
            ):
                raise ValueError("UNPROTECTED_STORE_ACL")


def _protected(directory: Path):
    """Verify local OS ownership and deny unrelated writers; fail closed on errors."""
    members = list(directory.iterdir())
    if os.name == "nt":
        paths = [directory, *members, *directory.parents]
        _check_windows_acls(_windows_acls(paths), len(members))
        return
    if os.name != "posix":
        raise ValueError("OPERATIONAL_PERMISSIONS_UNSUPPORTED")
    # An ancestor with shared write access can replace the protected directory.
    steward_uid = directory.stat().st_uid
    for path in [directory, *directory.parents]:
        info = path.stat()
        if info.st_uid not in {0, steward_uid} or info.st_mode & 0o022:
            raise ValueError("UNPROTECTED_STORE")
    for path in members:
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or info.st_uid not in {0, steward_uid}:
            raise ValueError("UNPROTECTED_STORE")
        if info.st_mode & 0o022:
            raise ValueError("UNPROTECTED_STORE")


def _is_link(path: Path) -> bool:
    if path.is_symlink():
        return True
    return bool(getattr(path.lstat(), "st_file_attributes", 0) & 0x400)


def load_registry(
    directory: str | Path, policy: Policy, *, simulate: bool
) -> AuthorityRegistry:
    directory = Path(directory).absolute()
    if any(_is_link(p) for p in [directory, *directory.parents]):
        raise ValueError("Registry path must not contain symlinks")
    if type(simulate) is not bool or simulate != policy.simulation:
        raise ValueError("MODE_MISMATCH")
    if not simulate:
        if str(directory).startswith("\\\\"):
            raise ValueError("REMOTE_STORE_UNSUPPORTED")
        _protected(directory)
    for name in ("registry.json", "decisions.sqlite3"):
        if (directory / name).exists() and _is_link(directory / name):
            raise ValueError("Registry members must not be symlinks")
    registry = AuthorityRegistry.from_dict(read_json(directory / "registry.json"))
    return _validate_registry(registry, policy, simulate=simulate)


def _validate_registry(registry: AuthorityRegistry, policy: Policy, *, simulate: bool):
    registry.validate()
    if registry.simulation != simulate:
        raise ValueError("MODE_MISMATCH")
    if registry.policy_digest != policy.content_digest:
        raise ValueError("POLICY_BINDING_MISMATCH")
    authorities = {a.authority_id: a for a in policy.authorities}
    for grant in registry.grants:
        authority = authorities.get(grant.authority_id)
        if (
            authority is None
            or authority.role != grant.role
            or not set(grant.actions) <= set(authority.actions)
            or not set(grant.purposes) <= set(policy.purposes)
            or not set(grant.recipients) <= set(policy.recipients)
            or not set(grant.classifications) <= set(policy.classifications)
        ):
            raise ValueError("REGISTRY_SCOPE_EXCEEDS_POLICY")
    if simulate:
        if not registry.registry_id.startswith("simulation:") or any(
            not grant.principal.startswith("fictional:") for grant in registry.grants
        ):
            raise ValueError("Simulation requires fictional registry identities")
    elif registry.registry_id.startswith("simulation:") or any(
        grant.principal.startswith("fictional:") for grant in registry.grants
    ):
        raise ValueError("Operational use rejects fictional identities")
    return registry


@contextmanager
def _database(directory: str | Path, *, writable=False):
    path = Path(directory).absolute() / "decisions.sqlite3"
    if path.exists() and _is_link(path):
        raise ValueError("Decision database must not be a symlink")
    # ro/rw never creates a missing database during evaluation or intake.
    uri = path.as_uri() + ("?mode=rw" if writable else "?mode=ro")
    connection = sqlite3.connect(uri, uri=True, timeout=10)
    try:
        with connection:
            yield connection
    finally:
        connection.close()


@contextmanager
def store_transaction(directory: str | Path):
    """Serialize publication, decision intake and supported registry updates."""
    with _database(directory, writable=True) as db:
        db.execute("BEGIN IMMEDIATE")
        yield db


def update_registry(
    directory: str | Path,
    policy: Policy,
    definition: AuthorityRegistry,
    *,
    simulate: bool,
):
    directory = Path(directory)
    with store_transaction(directory):
        load_registry(directory, policy, simulate=simulate)
        _validate_registry(definition, policy, simulate=simulate)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=directory, prefix=".registry-", delete=False
            ) as stream:
                temporary = Path(stream.name)
                stream.write((definition.to_json() + "\n").encode("utf-8"))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, directory / "registry.json")
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


def initialize_store(directory: str | Path, registry: AuthorityRegistry):
    """Provision a new store. Never overwrite an existing store or add authorities."""
    registry.validate()
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=False, exist_ok=False)
    write_new(directory / "registry.json", registry.to_dict())
    (directory / "registry.json").chmod(0o600)
    with closing(sqlite3.connect(directory / "decisions.sqlite3")) as db:
        with db:
            db.execute(
                "CREATE TABLE decisions (id TEXT PRIMARY KEY, scope TEXT NOT NULL, "
                "action TEXT NOT NULL, predecessor TEXT UNIQUE, body TEXT NOT NULL)"
            )
            db.execute(
                "CREATE UNIQUE INDEX one_root ON decisions(scope, action) "
                "WHERE predecessor IS NULL"
            )
    (directory / "decisions.sqlite3").chmod(0o600)


def _context(scope: dict) -> dict:
    """Validate context shape; callers must derive it from the bound records."""
    required = {
        "action",
        "scope_digest",
        "policy_digest",
        "purpose",
        "classifications",
        "recipients",
        "artifact_ids",
        "conditions",
        "simulation",
    }
    if type(scope) is not dict or set(scope) != required:
        raise ValueError("Malformed authorization context")
    _hash(scope["scope_digest"])
    _hash(scope["policy_digest"])
    if type(scope["simulation"]) is not bool:
        raise ValueError("Malformed simulation flag")
    for key in ("classifications", "recipients", "artifact_ids", "conditions"):
        if type(scope[key]) is not list or any(
            type(s) is not str or not s for s in scope[key]
        ):
            raise ValueError("Malformed scope list")
    if not scope["artifact_ids"]:
        raise ValueError("Missing product scope")
    return scope


def execution_context(scope: dict) -> dict:
    expected = {
        "schema_version",
        "action",
        "workflow_digest",
        "policy_digest",
        "input_digests",
        "code_digest",
        "environment_digest",
        "parameters",
        "purpose",
        "classification",
        "synthetic",
        "simulation",
        "artifact_ids",
    }
    if (
        type(scope) is not dict
        or set(scope) != expected
        or scope["schema_version"] != "idsov-execution-scope-v2"
        or scope["action"] != "execute"
        or scope["synthetic"] is not True
        or scope["simulation"] is not True
    ):
        raise ValueError("Requires a current synthetic execution scope")
    for key in (
        "workflow_digest",
        "policy_digest",
        "code_digest",
        "environment_digest",
    ):
        _hash(scope[key])
    return _context(
        dict(
            action="execute",
            scope_digest=digest(scope),
            policy_digest=scope["policy_digest"],
            purpose=scope["purpose"],
            classifications=[scope["classification"]],
            recipients=[],
            artifact_ids=scope["artifact_ids"],
            conditions=[],
            simulation=True,
        )
    )


def _check_claim(
    auth: Authorization,
    registry: AuthorityRegistry,
    policy: Policy,
    context: dict,
    now: datetime,
    *,
    intake=False,
) -> Evaluation:
    auth.validate()
    _context(context)
    if (
        auth.simulation != context["simulation"]
        or registry.simulation != auth.simulation
        or policy.simulation != auth.simulation
    ):
        return Evaluation("deny", "MODE_MISMATCH")
    if (
        auth.registry_reference != registry.registry_id
        or registry.policy_digest != context["policy_digest"]
        or context["policy_digest"] != policy.content_digest
    ):
        return Evaluation("deny", "REGISTRY_OR_POLICY_MISMATCH")
    if auth.action != context["action"] or auth.scope_digest != context["scope_digest"]:
        return Evaluation("deny", "SCOPE_MISMATCH")
    grant = next((g for g in registry.grants if g.authority_id == auth.issuer), None)
    if grant is None or grant.role != auth.role or not grant.active:
        return Evaluation("deny", "AUTHORITY_INACTIVE_OR_UNKNOWN")
    issued = _time(auth.issued_utc)
    if issued > now:
        return Evaluation("deny", "FUTURE_ISSUANCE")
    if _time(grant.valid_from) > issued or _time(grant.valid_from) > now:
        return Evaluation("deny", "AUTHORITY_NOT_YET_VALID")
    if grant.expires_utc and _time(grant.expires_utc) <= now:
        return Evaluation("deny", "AUTHORITY_EXPIRED")
    if (
        auth.action not in grant.actions
        or context["purpose"] not in grant.purposes
        or not set(context["recipients"]) <= set(grant.recipients)
        or not set(context["artifact_ids"]) <= set(grant.artifact_ids)
        or not set(context["classifications"]) <= set(grant.classifications)
    ):
        return Evaluation("deny", "AUTHORITY_SCOPE_DENIED")
    # A revocation stays effective even if its optional expiry has passed.
    if (
        auth.decision != "revoked"
        and auth.expires_utc
        and _time(auth.expires_utc) <= now
    ):
        return Evaluation("deny", "AUTHORIZATION_EXPIRED")
    if intake and not auth.simulation and grant.principal != principal():
        return Evaluation("deny", "ISSUER_PRINCIPAL_MISMATCH")
    return Evaluation("allow", "CLAIM_VALID")


def record_decision(
    directory: str | Path,
    policy: Policy,
    context: dict,
    authorization: Authorization,
    *,
    simulate: bool,
) -> None:
    """Steward intake. An immutable history is the authority for later checks."""
    with store_transaction(directory) as db:
        registry = load_registry(directory, policy, simulate=simulate)
        now = datetime.now(timezone.utc)
        result = _check_claim(
            authorization, registry, policy, context, now, intake=True
        )
        if not result.allowed:
            raise ValueError(result.reason)
        policy_result = evaluate_policy(
            policy,
            action=context["action"],
            purpose=context["purpose"],
            classifications=context["classifications"],
            recipients=context["recipients"],
            conditions=context["conditions"],
            simulation=simulate,
        )
        if authorization.decision == "approved" and not policy_result.allowed:
            raise ValueError(policy_result.reason)
        old = authorization.supersedes
        if old is not None:
            row = db.execute("SELECT body FROM decisions WHERE id=?", (old,)).fetchone()
            if row is None:
                raise ValueError("MISSING_PREDECESSOR")
            previous = Authorization.from_dict(json.loads(row[0]))
            if (
                previous.scope_digest != authorization.scope_digest
                or previous.action != authorization.action
                or previous.registry_reference != authorization.registry_reference
                or _time(previous.issued_utc) > _time(authorization.issued_utc)
            ):
                raise ValueError("INVALID_PREDECESSOR")
            if db.execute(
                "SELECT 1 FROM decisions WHERE predecessor=?", (old,)
            ).fetchone():
                raise ValueError("PREDECESSOR_ALREADY_SUPERSEDED")
        elif authorization.decision == "revoked":
            raise ValueError("REVOCATION_REQUIRES_PREDECESSOR")
        try:
            db.execute(
                "INSERT INTO decisions VALUES (?, ?, ?, ?, ?)",
                (
                    authorization.authorization_id,
                    authorization.scope_digest,
                    authorization.action,
                    old,
                    authorization.to_json(),
                ),
            )
        except sqlite3.IntegrityError as error:
            raise ValueError(
                "DUPLICATE_DECISION_OR_SCOPE: supersede the current record"
            ) from error


def inspect_decision(directory: str | Path, authorization_id: str) -> Authorization:
    with _database(directory) as db:
        row = db.execute(
            "SELECT body FROM decisions WHERE id=?", (authorization_id,)
        ).fetchone()
    if row is None:
        raise ValueError("UNRECORDED_AUTHORIZATION")
    return Authorization.from_dict(json.loads(row[0]))


def _check_recorded(db, registry, policy, context, authorization, now, *, simulate):
    result = _check_claim(authorization, registry, policy, context, now)
    if not result.allowed:
        return result
    row = db.execute(
        "SELECT body FROM decisions WHERE id=?", (authorization.authorization_id,)
    ).fetchone()
    if row is None or row[0] != authorization.to_json():
        return Evaluation("deny", "UNRECORDED_OR_ALTERED_AUTHORIZATION")
    if db.execute(
        "SELECT 1 FROM decisions WHERE predecessor=?",
        (authorization.authorization_id,),
    ).fetchone():
        return Evaluation("deny", "AUTHORIZATION_SUPERSEDED")
    if authorization.decision != "approved":
        return Evaluation(
            "requires_review"
            if authorization.decision == "requires_review"
            else "deny",
            "DECISION_" + authorization.decision.upper(),
        )
    return evaluate_policy(
        policy,
        action=context["action"],
        purpose=context["purpose"],
        classifications=context["classifications"],
        recipients=context["recipients"],
        conditions=context["conditions"],
        simulation=simulate,
    )


def check_authorization(directory, policy, context, authorization, *, simulate):
    registry = load_registry(directory, policy, simulate=simulate)
    with _database(directory) as db:
        return _check_recorded(
            db,
            registry,
            policy,
            context,
            authorization,
            datetime.now(timezone.utc),
            simulate=simulate,
        )


def check_publication_claims(db, directory, policy, claims, *, simulate):
    """Recheck both claims after ACL inspection, using one current clock snapshot.

    The exporter must already hold store_transaction through publication.
    """
    if not db.in_transaction:
        raise ValueError("PUBLICATION_REQUIRES_STORE_TRANSACTION")
    registry = load_registry(directory, policy, simulate=simulate)
    now = datetime.now(timezone.utc)
    for authorization, context in claims:
        result = _check_recorded(
            db, registry, policy, context, authorization, now, simulate=simulate
        )
        if not result.allowed:
            return result
    return Evaluation("allow", "PUBLICATION_CLAIMS_CURRENT")
