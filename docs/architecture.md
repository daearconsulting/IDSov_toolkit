# Lifecycle architecture (M0–M3)

M0 defines validated records for local analysis → governed outputs → authorized
export. M1 adds a simulation-only runner for the bundled synthetic drought fixture;
see [the local walkthrough](local_demo.md). M2 adds scoped local registries, immutable decision intake, policy outcomes and
expiry/revocation checks; see [steward review](steward_review.md). M3 adds [authorized packaging and verification](authorized_export.md). A valid record never
grants permission.

## Boundaries and lifecycle

1. An operator supplies explicit workflow, Nation configuration and policy files.
2. The reference runner checks a recorded fictional scoped execution decision
   against the current local registry before running a reviewed built-in algorithm.
3. A completed run inventories local artifacts and their lineage. Every artifact
   starts pending, including PUBLIC-classified products.
4. A steward reviews a release request that binds exact artifact bytes, metadata,
   recipients, purpose, conditions and policy version.
5. The M3 exporter verifies the decision, current policy and revocation state,
   then publishes only a verified snapshot of the permitted members.

Execution permission and release permission are separate actions. Existing audit
scores, provenance publication_status and classification labels are never
operational authorization. M0 does not change those APIs or their teaching guards.

## Trust and responsibilities

The Nation chooses authorities, applicable frameworks, classifications, purposes,
recipients, evidence requirements and governance processes. Classifications are
labels with no built-in ranking. Unresolved authority, incompatible conditions or
unsupported governance requirements must become requires_review and block action;
M0 can represent that outcome but does not calculate it. Unknown contract fields
and schema versions fail validation instead of being ignored.

A typed issuer name, role or evidence reference is only a claim. Future operational
components must verify scope, registry membership, integrity, current validity,
supersession and revocation. The initial operational trust boundary will require
steward-controlled policy/registry files and operating-system permissions.
Cryptographic issuer authentication is not provided by M0 or by content hashes.

The toolkit will mediate its own exports. It cannot prevent arbitrary filesystem
copying, make an untrusted algorithm safe, or retrieve previously distributed
copies. Scientific result reproducibility is separate from byte-identical run
records, whose IDs and timestamps vary.

## Teaching separation

Both supplied profiles explicitly bind existing fictional teaching configurations
and set simulation: true. Operational policy loading rejects either teaching
configuration or simulation policy, even when the environment selects a teaching
configuration. Teaching configurations cannot be paired with a non-simulation
policy. There is no policy-loading fallback to IDSOV_CONFIG or a default file.
Existing ProvenanceRecord teaching records still cannot assert publication approval.

Synthetic demonstration runs must be simulated. A simulated Authorization may use
an approved decision for a fictional exercise; this does not change the provenance
publication guard or establish real authority. Future operational consumers must
reject simulated authorizations, requests, runs and export manifests too; parsing
these records alone does not perform that contextual check.

## Provenance privacy and compatibility

Run records contain private paths and complete lineage. Export manifests are a
separate minimal contract. Paths, identities, evidence references and source
relationships must not be copied automatically into public metadata. A future
release review covers the metadata as well as analytical results.

The new module is additive. It does not import lifecycle permission semantics into
audit.py, change legacy provenance serialization or convert old approval fields.
Existing teaching loaders keep their existing behavior; only Policy.load requires
explicit paths. M1 connects the records to fictional local execution. M2 adds
local authority checks and governed release reviews. M3 adds export controls; M4 will add independent offline delivery.
