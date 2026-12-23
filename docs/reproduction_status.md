# Historical M4 implementation and verification baseline

This is the original local baseline, retained with its original hashes and
observations. The earlier pending remote-CI entries below were subsequently
superseded for M4 commit `26eb8087a9e1e53b9d6537ff9476fc308f6041ef` by the
passing run linked in [the support matrix](pilot_support_matrix.md). They are
not the current status of M5/W0 or of planned Windows/ArcGIS interfaces.
The rest of this note is historical.

Version: 2.0.0rc1 (development release candidate; no new public release asserted).

Implemented: exact platform wheel locks, teaching-asset hash lock, offline bundle
builder/installer, fresh-venv reproduction driver, operator/steward/reviewer guides,
lesson 12 and Windows/Linux CI gates. Existing teaching safeguards remain.

Local verification completed:

- 185 unit tests passed; 2 Windows symlink tests skipped because the host cannot
  create symlinks. Lint and Git whitespace checks passed.
- Windows x64 CPython 3.12.12 bundle built and verified. SHA-256:
  0d113516e32a5da19c7ba46e88aec1ea07176f589fd64279052ad3c24bd3722b
- A new venv installed the exact 65 dependency wheels plus toolkit 2.0.0rc1 using
  no index, no dependency resolution and mandatory hashes; pip check passed.
- Native scientific imports, independent static references, repeated CSV bytes,
  exact export inventory, unrecorded/revoked denial, tamper rejection and the second
  fictional policy were verified outside the source checkout.
- Lesson 12 executed successfully in a fresh installed-package kernel.
- All 13 repository notebooks (00-12) then passed in separate fresh kernels using
  the clean installed environment, with HTTP/socket guards; no notebook outputs
  were saved.                                                               
- Linux x64 bundle built with 66 dependency wheels; wheel hashes, tags and complete
  dependency closure were validated. SHA-256:
  5c83d913d5af3fa5e063c126e27478f43c3b85b498d36c0b501f7526f6456401

Remaining release gates:

- Linux native execution and the OS network-isolated CI job have not run in this
  local Windows session. The CI job is implemented and requires loopback-only namespace evidence
  before installation; it does not silently downgrade to --no-index alone.
- The Windows check did not establish OS-wide network isolation. Its report
  explicitly says network.verified=false.
- Independent science/governance/usability review remains pending. Automated
  reports explicitly state independent_human_review=not_performed.

These bundles demonstrate fictional local computation and simulated authorization.
They do not establish actual Nation authority, research approval, sharing approval
or framework certification. Remote CI evidence will be added from the dedicated validation branch.
