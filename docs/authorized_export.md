# Authorized export packaging and verification (M3)

M3 packages exact approved artifact bytes and canonical approved metadata. It does
not transmit the package, authenticate a recipient, or mark teaching provenance
as publication-approved. Start with the [local run](local_demo.md) and
[M2 steward review](steward_review.md) to obtain a completed synthetic run, release
review envelope and recorded simulated release approval.

## Export and verify (PowerShell)

Reuse $governance and $runDir from the M2 walkthrough. The destination directory
must exist; an existing package is never replaced.

```powershell
New-Item -ItemType Directory -Force outputs/packages | Out-Null
python -m toolkit.cli export @governance --run $runDir --request outputs/release_request.json --authorization outputs/release_decision.json --destination outputs/packages/drought_summary.zip
python -m toolkit.cli verify-package outputs/packages/drought_summary.zip --request outputs/release_request.json --simulate
```

The export command returns a SHA-256 digest. Retain that value through an approved,
trusted channel and optionally supply it with --sha256 to verify-package. The
optional --request argument binds verification to a locally trusted ReleaseReview;
the private request envelope is not shipped inside the package.

You may add --metadata outputs/release_metadata.json to export. Its JSON values
must exactly match the approved request metadata. Input formatting/whitespace is
not authorization scope: the output always uses the toolkit's canonical UTF-8 JSON
plus one LF. Any changed value, key, recipient, purpose, condition, artifact
selection or run binding requires a new review and decision.

After recording the M2 revocation, another export to a new destination must fail.
Expiry, grant deactivation and supersession similarly block subsequent export.
An existing package is not remotely recalled; this tool does not distribute files.

## Exactly what is packaged

For the primary annual-summary demonstration the ZIP contains exactly:

```
artifacts/annual.csv
manifest.json
metadata.json
```

An authorized request can select other declared CSV products, but selection must
be explicit. All selected bytes are checked against the reviewed artifact hashes
and sizes. The exporter never recursively copies a working directory. Monthly
observations, coverage diagnostics, staged inputs, authorization records, reviewer
identities, private evidence references and source paths are absent unless they
are themselves explicitly selected/reviewed content. M3 supports CSV artifacts
only; unsupported product types fail rather than being renamed or converted.

metadata.json is the complete approved metadata object, without automatically
added technical/private fields. The manifest contains only schema_version,
release_reference, request_digest, members, conditions and simulation. It binds
all non-manifest members with SHA-256. request_digest binds the complete M2
ReleaseReview envelope; the manifest excludes itself to avoid self-reference.
Purpose and recipient identifiers remain in the private request rather than being
automatically disclosed. See examples/expected/release_manifest.json for an
illustrative, fictional manifest, not a real release decision.

Simulation is explicit: the manifest has simulation=true and its release reference
starts SIMULATED-. Simulation export and verification require --simulate. The
existing synthetic input, fictional registry, operational-mode and provenance
publication guards are unchanged. Extracted CSV bytes remain exactly those
reviewed; their package label is not silently inserted into analytical data.

## Publication protocol

1. Reload explicit Nation configuration, current policy, request envelope and
   candidate decision. Validate the completed run/lineage and all artifact bytes;
   require current recorded execution and release approvals.
2. Create a private staging directory on the destination filesystem. POSIX uses
   owner-only permissions. Windows creates it atomically with a protected DACL
   granting only the current user and SYSTEM access; children inherit that DACL.
3. Copy only selected artifacts, hashing during the copy. Generate canonical
   metadata and the minimal manifest, then write and verify a staged ZIP.
4. Acquire the local decision database's BEGIN IMMEDIATE transaction. Reload and
   recheck governance and run contents; verify the staged ZIP against the approved
   review and the first staged-package digest. Recheck current permissions and
   expiry immediately before publication.
5. Publish atomically without overwriting. Windows uses no-clobber rename; POSIX
   uses a no-clobber hard link. Both stay on one filesystem and fail rather than
   falling back to a partially visible copy. Remove staging on success or failure.

Decision intake and update-registry use the same transaction boundary. A revocation
recorded before the final transaction prevents publication. A concurrent intake
that reaches the locked boundary later waits until publication completes, then
blocks future exports. Superseding decisions are never applied halfway through a
publication. The exporter requires write access to the decision database to hold
this publication boundary; offline verification requires no registry access.

Export does not change Run artifacts from pending or mutate legacy provenance.
Failed runs, failed checks and failed publication produce no final deliverable.
A destination created by another writer is preserved. Temporary staging is cleaned;
hard process termination can leave an owner-protected temporary directory for
operator cleanup. Filesystem durability across power loss and remote/distributed
filesystems are not certified by this release.

## Registry administration and trust boundary

To deactivate or narrow a grant, prepare a reviewed registry definition with the
same governing policy binding, then use:

```powershell
python -m toolkit.cli update-registry @governance --definition outputs/reviewed_registry.json
```

This validates the definition and atomically replaces registry.json under the same
transaction used by publication and decision intake. It does not discard decision
history. Operational mode still enforces protected storage and principal binding.
Deploy policy/configuration changes while publication is quiescent, and use the
supported registry/decision APIs for concurrent governance changes. Direct file or
database edits by privileged administrators are outside the serialized protocol;
local OS trust and Nation-directed provisioning remain prerequisites.

## Offline verifier limits

verify-package reads the archive without extracting it. It rejects duplicate or
case-colliding names, missing/extra members, traversal, absolute paths, reserved
Windows names, symlinks/special files, encryption, compressed members, unsupported
schema fields, invalid JSON, digest mismatches and noncanonical ZIP layout. It
bounds members to 128, each member to 64 MiB, total payload to 256 MiB and each JSON
member to 1 MiB. M3 ZIPs use stored entries, fixed timestamps, sorted ASCII portable
paths and canonical JSON. This is a toolkit format, not a generic ZIP validator.

A valid package is internally consistent. Without an independently trusted review
or package digest, an attacker could rewrite content and its embedded hashes.
The verifier therefore reports issuer_authenticated=false and
authorization_current=false, even when request_bound=true. It does not infer
current authority, expiry or revocation from offline bytes. Re-run the online
check-decision/export flow against the current local registry for those checks.

Tests cover blocked unrecorded export, exact artifact/metadata bytes, expiry and
revocation during staging, the final expiry recheck, concurrent revocation ordering,
no-clobber publication, staging cleanup, and hostile or tampered ZIPs. The existing
teaching and scientific-reference tests remain part of the regression suite.
