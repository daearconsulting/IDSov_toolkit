# Reproducibility and independent review

The automated acceptance case is fictional local drought analysis → governed
outputs → authorized simulated export. This release candidate does not assert
Nation approval, conformance certification or an independent human review.

## What the automated verifier establishes

1. The transferred bundle matches a supplied trusted digest, when provided, and
   every member matches its inventory. Dependency locks are platform-specific and
   include exact wheel filenames, versions and SHA-256 values.
2. Installation completes in a new venv with only local wheels and no dependency
   resolution or index access. The complete installed distribution set equals the
   reviewed dependency lock plus the toolkit wheel.
3. The toolkit is imported from that venv with Python isolated mode, outside the
   checkout. Native scientific dependencies import successfully.
4. A separate standard-library CSV reader compares outputs with the static
   Decimal-based reference artifacts. There are 43 complete annual rows and 1992
   and 2024 are excluded. Years/counts/coverage are exact; PDSI means use absolute
   tolerance 1e-10 and relative tolerance 1e-12.
5. Two runs in the same locked environment produce identical analytical CSV bytes.
   Run IDs, timestamps, paths, authorization IDs and package hashes may differ.
6. Unrecorded export and export after revocation are denied. Altered ZIP contents
   are rejected. Only the annual CSV, approved metadata and minimal manifest enter
   the successful package; every source artifact remains pending.
7. The second fictional governance profile requires further review for the same
   proposed activity. Lesson 12 runs independently with a fresh kernel.

The outer verifier records actual OS network evidence separately. On Linux,
loopback-only namespace evidence is required by the isolated CI job. Windows
no-index tests do not establish OS-wide isolation. A local report that says
network.verified=false must not be described as a network-isolated proof.

## What remains distinct

Independent automated execution is not an independent **person** reviewing the
science, governance model or usability. The static references were calculated
separately from the implementation, but an external human review has not been
performed. Reports explicitly retain independent_human_review=not_performed.

The bundle requires a separately provisioned base Python interpreter and local
storage. Native wheel hashes identify a particular build, not every CPU/library
or operating-system condition. Cross-platform scientific tolerances do not claim
bit-identical independent builds or universal numerical equivalence. Content
hashes do not authenticate an issuer without a trusted transfer reference.

## Independent operator/reviewer exercise

Give a reviewer who did not implement the change only the verified bundle, approved
base interpreter and operator guides. Ask them to:

- install with outbound networking disabled by their environment administrator;
- reproduce the scientific comparison and inspect missing-year diagnostics;
- explain the local lineage, policy version and recorded decision scopes;
- observe denial before intake and after revocation;
- inspect the exact package members and explain offline verification's limits;
- complete lesson 12's decision exercise and independent memo;
- identify unclear steps without relying on the implementation author.

Preserve verification-report.json, install.log, platform/interpreter details and
external isolation evidence. Do not publish personal paths, authority stores,
private evidence references or actual Nation data without separate review.

## Human review record (blank template)

Status: pending. Complete outside the automated report; software must not invent a
reviewer's identity or turn successful execution into a governance approval.

| Field | Reviewer entry |
|---|---|
| Reviewed bundle SHA-256 and target | |
| Reviewer and relevant role | |
| Review date | |
| Independence from implementation | |
| Base interpreter/OS/architecture | |
| OS isolation procedure and evidence | |
| Scientific comparison findings | |
| Governance and teaching-safeguard findings | |
| Operator usability findings | |
| Deviations, unresolved issues and disposition | |
| Evidence references and permitted disclosure | |

The software implementation can be ready for this exercise while the human
review gate remains pending. Do not publish a production deployment or a claim
of Nation authorization solely because CI or this demonstration passes.
