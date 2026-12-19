# Lifecycle contracts: idsov-lifecycle-v1

Implemented in toolkit/contracts.py using the standard library plus the existing
PyYAML dependency for policy files. Every record requires schema_version exactly
idsov-lifecycle-v1. All fields listed below are required, including nullable fields;
unknown fields fail. from_dict recursively parses nested records. Direct Python
construction requires typed nested records. Both paths validate. to_dict, to_json
and content_digest revalidate, including nested mutable containers.

## Record fields

| Record | Required fields beyond schema_version |
|---|---|
| Workflow | workflow_id, version, entry_point, parameters, inputs, outputs, network |
| Authority | authority_id, role, actions |
| Policy | policy_id, version, nation_config, nation_config_digest, simulation, authorities, purposes, recipients, classifications, release_review |
| Artifact | artifact_id, media_type, sha256, size, private_path, parents, classification, release_state |
| Run | run_id, status, started_utc, finished_utc, input_digests, workflow_digest, code_digest, environment_digest, parameters, policy_digest, artifacts, synthetic, simulation |
| Authorization | authorization_id, action, issuer, role, registry_reference, evidence_reference, scope_digest, decision, issued_utc, expires_utc, supersedes, simulation |
| ReleaseRequest | request_id, run_id, artifact_digests, metadata, recipients, purpose, conditions, policy_digest, simulation |
| ExportManifest | release_reference, request_digest, members, conditions, simulation |

Identifiers, versions, references and descriptive fields are nonempty strings
without control characters. Hashes are lowercase 64-character SHA-256 hex strings.
Booleans must be actual booleans; integer sizes cannot be booleans. Parameters and
metadata are JSON mappings; NaN and infinity are rejected. Lists are ordered and
order contributes to the digest. Empty conditions means no additional listed
conditions, not unconditional permission. Free-text conditions require human review;
they are not executable expressions.

- Workflow inputs/outputs are distinct nonempty lists of safe relative paths.
  network is disabled. entry_point is a registry key, never permission to import
  or execute arbitrary code. The M1 registry resolves reviewed built-ins only.
- Authority actions are distinct execute/release values. Authorities must have
  unique IDs. Policy purposes, recipients and classifications are nonempty distinct
  lists. Classifications are uninterpreted labels; UNCLASSIFIED and GITIGNORED fail.
- Policy release_review is required, requires_review or deny. required means an
  explicit scoped steward decision is needed; requires_review represents an
  unresolved governance step that must block automatic action; deny prohibits the
  proposed release. These are profile declarations, not evaluated decisions.
- Artifact release_state is pending only in v1. Authorization is represented
  separately, rather than mutating an artifact into an approved state. Parents
  are input or artifact IDs. Self-parenting and duplicate parents fail.
- Run status is completed or failed; these are finalized records, not mutable
  progress records. Timestamps must include UTC; finish cannot precede start.
  Completed runs require artifacts. Input/artifact IDs cannot collide; missing
  lineage parents and cycles fail. Synthetic demonstration runs require simulation.
  code_digest identifies the toolkit source snapshot;
  environment_digest identifies the exact dependency lock. Workflow and policy
  digests bind the complete corresponding contract.
- Authorization action is execute/release. decision is approved, denied, revoked
  or requires_review. issued_utc is UTC; expires_utc is null or later UTC time.
  supersedes is null or a different authorization ID, including for revocation.
  Future issuance, expiry relative to now, issuer identity, scope and revocation
  chains require contextual checks in M2. scope_digest binds the complete release
  request for release; execution scope specification is documented below.
- ReleaseRequest artifact_digests maps opaque artifact IDs to hashes; recipients
  are distinct and nonempty. metadata is the exact proposed export metadata, not
  private provenance. Changing any field changes the request content digest.
- ExportManifest members maps safe package-relative paths to hashes. Members must
  be nonempty; they exclude the manifest itself to avoid self-referential hashing.
  request_digest binds the approved request. release_reference must be selected
  for safe disclosure by the release review; validation alone cannot ensure privacy.

Safe paths use POSIX separators, are relative, and contain no empty, dot, parent,
backslash or colon components. Actual symlinks, platform-specific reserved names,
archive collisions and filesystem containment require exporter checks in M3.

## Canonical serialization and digests

canonical_json uses Python JSON with sorted mapping keys, compact separators,
ensure_ascii=False and allow_nan=False. UTF-8 encoding is hashed with SHA-256.
This toolkit profile is not a claim of RFC 8785 or cross-language canonicalization.
It does not normalize Unicode or equate floating-point/integer representations.
content_digest is computed, never a self-referential field stored in the record.
file_digest hashes exact file bytes in streaming chunks. Hashes establish content
binding and change detection, not identity or authorization authenticity.

Policy nation_config is a repository-relative documentation reference. The actual
file is supplied explicitly as config_path, and its bytes must match
nation_config_digest; no path is fetched automatically. The fictional bound configs
have LF checkout rules in .gitattributes so their hashes survive Windows/Linux
checkout. Any intentional config edit requires reviewing and regenerating its
policy binding. .gitattributes does not automatically bind future policy files.

## Explicit policy loading

```python
from toolkit.contracts import Policy

policy = Policy.load(
    "config/policies/teaching_river.yaml",
    config_path="config/teaching_example.yaml",
)
print(policy.content_digest)
# The same call with operational=True raises ValueError.
```

Loading validates the existing Nation configuration, exact content binding and
classification membership. It does not provision authorities, evaluate a release
or trust an evidence reference. operational=True rejects simulation/teaching
profiles; it is a mode guard, not production deployment certification.

## Fictional profiles

Both profiles use classroom_drought_summary and fictional_classroom_partner.
River requires explicit release review; Mountain marks release as requires_review
pending additional governance resolution. Neither grants export permission. M2
will demonstrate different evaluated outcomes using these declarations.

Schema changes must use a new supported version and documented migration. Do not
silently discard fields or migrate publication_status into authorization.

## M1 execution scopes and runtime provenance

The M2 runner emits idsov-execution-scope-v2 (adding explicit artifact_ids) with action=execute, workflow_digest,
policy_digest, input_digests, code_digest, environment_digest, normalized parameters,
purpose, classification, synthetic=true and simulation=true. The entire canonical
mapping is bound by Authorization.scope_digest. Scopes are generated from validated
files by prepare/CLI; the runner never accepts a caller-supplied scope as preflight.
M1 only permits a teaching configuration, simulation policy and exact known fixture.
M2 checks recorded scoped authority and supersession/revocation. The drought
runner remains synthetic-only; operational storage checks are described in the
steward guide.

Run.environment_digest binds the exact runtime-lock file bytes. environment.json
records Python, platform, interpreter and exact workflow dependency versions.
Run.code_digest binds a mapping of normalized UTF-8 toolkit source-file digests
(read_text normalizes line endings); code_identity.json also records Git commit
and dirty state where available, or installed distribution/RECORD metadata.
Source content, rather than Git cleanliness, identifies the code executed.
This is not a wheel-file checksum or a claim that version strings identify all
native dependency builds. Offline installation and native platform locks are M4.

## M2 registry and release review contracts

AuthorityGrant and AuthorityRegistry use idsov-lifecycle-v1 and the same strict
parsing rules as the M0 records. Registry fields: registry_id, policy_digest,
simulation, grants. Grant fields: authority_id, role, principal, actions, purposes,
recipients, artifact_ids, classifications, active, valid_from, expires_utc. Scope
lists are distinct and nonempty; expiry is nullable and must follow valid_from.
Registry IDs and principals are explicitly fictional in simulation mode. The
operational permission and principal checks are contextual, not schema validation.

ReleaseReview uses idsov-lifecycle-v1 with request (a nested ReleaseRequest) and
run_digest. Authorization.scope_digest binds ReleaseReview.content_digest for
release, covering the complete underlying run as well as the M0 request fields.
Bare legacy requests do not establish operational release permission.

The decision database is a locally protected SQLite store with an immutable ID
key, a unique root per scope/action, and a unique predecessor link. API intake
checks each predecessor's scope, action, registry and time ordering and serializes
updates with BEGIN IMMEDIATE. See [steward review](steward_review.md) for effective
status semantics, trust boundaries and the CLI walkthrough.

## M3 package contract

ExportManifest remains the strict M0 record. In M3, request_digest is the M2
ReleaseReview digest. release_reference is SIMULATED- plus that digest in
simulation mode, or release- plus that digest otherwise. members is the exact
allowlist of artifacts/<artifact_id>.csv and metadata.json with content hashes.
manifest.json is the only additional member and is not self-hashed. Conditions
and simulation must match the reviewed request. Metadata is the exact approved
JSON object, canonically serialized with one LF.

The stored ZIP container has fixed timestamps, sorted portable names and no
comments/extra fields. The verifier rejects unsupported container features and
checks integrity; it never treats an embedded manifest as issuer authentication
or proof of current authorization. See [authorized export](authorized_export.md)
for limits, trust bindings and teaching-mode behavior.
