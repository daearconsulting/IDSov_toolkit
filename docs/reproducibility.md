# Reproducibility and independent review

The automated acceptance case is fictional local drought analysis -> governed
outputs -> authorized simulated export. This release candidate does not confer
Nation approval or conformance certification.

Program staff start with [the operator guide](operator_start.md); helpers prepare
the environment through [maintainer delivery](maintainer_delivery.md) and
[assisted installation](offline_install.md). [The support matrix](pilot_support_matrix.md)
records exact evidence and unknown targets. [Pilot acceptance](pilot_acceptance.md)
defines later standalone Windows and licensed ArcGIS checks.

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
loopback-only namespace evidence is required by the isolated CI job.                                          
## What remains distinct

Independent automated execution does not have an independent person reviewing the
science, governance model or usability. The static references were calculated
separately from the implementation. Reports explicitly retain independent_human_review=not_performed.

The bundle requires a separately provisioned base Python interpreter and local
storage. Native wheel hashes identify a particular build only. Content
hashes do not authenticate an issuer without a trusted transfer reference.

## Human review record (blank template)

Status: pending. Complete outside the automated report.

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

                                                                                        