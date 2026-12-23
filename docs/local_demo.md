# Synthetic drought workflow: technical walkthrough

M1 implements a reviewed built-in drought workflow and a simulation-only runner.
It accepts the exact bundled synthetic fixture and a fictional teaching policy.
It does not accept operational inputs. M2 adds the local
authority registry and recorded expiry/revocation checks. See
[steward review](steward_review.md) for release requests; [M3](authorized_export.md) implements authorized export packaging.

Audience: technical helpers and maintainers inspecting individual lifecycle steps.
Staff start with [the operator guide](operator_start.md). For the existing complete
guided exercise, helpers use [readiness](operator_readiness.md); this longer path
is optional.                                                                         

## Install and choose an environment

Prepare the environment using [maintainer delivery](maintainer_delivery.md) or
[assisted offline installation](offline_install.md). An installed package exposes
`idsov`; from the source checkout `python -m toolkit.cli` is also available.
This source walkthrough uses example helper modules that are not included in
offline bundles; bundle users should use the guided exercise instead.

examples/workflows/runtime-lock.json records the tested Python 3.12.12 workflow
runtime (including pandas 2.3.3 and NumPy 2.3.3). The runner checks exact Python and
workflow dependency versions before executing. This JSON is a version lock for
comparison, not an installable, hash-verified or platform-complete environment
bundle. The current [offline delivery](offline_install.md) provides hash-locked
platform wheel bundles separately. The runtime record can contain null versions.
Other toolkit capabilities may require dependencies beyond this narrow workflow closure.

If using another environment, capture and review its lock explicitly with
`python -m toolkit.cli environment-lock --output outputs/runtime-lock.json` and use
that path below. Capturing a new lock documents the current runtime; it does not
install packages, establish reproducibility with a previous runtime or approve
that runtime scientifically. The command refuses to replace an existing lock.

## Fictional end-to-end walkthrough (PowerShell)

Run from the repository root with Python from the intended environment. Use the
committed lock only when that environment matches it exactly.

```powershell
New-Item -ItemType Directory -Force outputs | Out-Null
python -m toolkit.cli init-registry --config config/teaching_example.yaml --policy config/policies/teaching_river.yaml --definition config/registries/teaching_river.json --registry outputs/local_authority --simulate
$common = @(
  '--workflow', 'examples/workflows/drought_summary.yaml',
  '--config', 'config/teaching_example.yaml',
  '--policy', 'config/policies/teaching_river.yaml',
  '--input-root', 'examples/data',
  '--lock', 'examples/workflows/runtime-lock.json',
  '--purpose', 'classroom_drought_summary',
  '--classification', 'PUBLIC',
  '--registry', 'outputs/local_authority',
  '--simulate'
)
python -m toolkit.cli validate @common
python -m toolkit.cli execution-scope @common --output outputs/execution-scope.json
```

The scope binds workflow/version, normalized parameters, exact input and policy,
source snapshot, environment-lock bytes, purpose, classification and simulation
status. Validation and scope creation are read-only apart from the explicitly
requested scope file; neither grants permission or creates analytical outputs.

Run the following without an execution record to observe a denial:

```powershell
python -m toolkit.cli run @common --authorization outputs/missing.json --workspace outputs/local_runs
```

For this fictional River classroom exercise only, create a visibly simulated
execution decision. This example helper is not part of the operational CLI and
cannot issue real permission. It uses the fictional River steward and expires
in one hour. It does not grant sharing or publication approval.

```powershell
python -m examples.authorizations.simulate_execution --scope outputs/execution-scope.json --output outputs/execution.json --simulate
python -m toolkit.cli record-decision --config config/teaching_example.yaml --policy config/policies/teaching_river.yaml --registry outputs/local_authority --execution-scope outputs/execution-scope.json --decision outputs/execution.json --simulate
python -m toolkit.cli run @common --authorization outputs/execution.json --workspace outputs/local_runs
```

Copy run_dir from the JSON response into this command:

```powershell
python -m toolkit.cli inspect-run --run 'outputs/local_runs/run-<id>'
```

Every run gets a new directory. Registry initialization is a one-time setup and
refuses an existing store. For a new exercise in the same store, supply
--supersedes <current_execution_authorization_id> to the fictional execution helper
when the execution scope is unchanged. Superseding the old execution record also
makes its previous runs ineligible for release in this conservative reference model. 
The scope and decision commands refuse to overwrite
an existing file; use new filenames for a new exercise. Changing bound code, input,
policy, parameters or lock requires a fresh execution scope and simulated decision.
Omitting --simulate always blocks M1 execution, including for a nonteaching policy.

## Outputs and failure behavior

Each run contains:

- run.json: finalized M0 Run record, completed or failed.
- execution_scope.json and authorization.json: exact simulated execution scope and
  fictional evidence record; no release permission.
- workflow.json, policy.json, code_identity.json and environment.json: local
  provenance, source-file hashes, development commit/dirty state where available,
  and exact workflow dependency versions. Installed builds also record distribution
  version and a RECORD digest when available; this is not a wheel-file digest.
- inputs/observations.csv: snapshot of the exact synthetic input analyzed.
- results/monthly.csv, annual.csv and coverage.csv: declared CSV products only.
- failure.json: local diagnostic when execution fails.

All artifact records are pending, even with PUBLIC classification. The runner
checks issuer/role/action against the fictional profile, exact scope, decision,
issuance/expiry and explicit simulation registry reference. It also requires the 
exact decision to be recorded in the local immutable store;
current grant scope, expiry, deactivation and supersession are checked. These
fictional checks do not authenticate an actual Nation steward.

The runner stages a snapshot and checks original and staged input bytes after
execution. It also rechecks configuration, policy, workflow, code and lock/runtime
identity before declaring completion. Unexpected outputs or failed checks produce
a failed run with no releasable artifact inventory. Candidate files may remain
locally for diagnosis; failed runs must never become release candidates. Hard
process termination can leave an incomplete directory without run.json; that is
not a completed run. Reruns never overwrite prior runs.

Run directories request owner-only permissions on POSIX. Windows ACLs and the
workspace's approved storage requirements remain the operator's responsibility.
These files contain private paths and local evidence references. Do not copy them
automatically into an export package or commit them to Git.

## Scientific and reproducibility checks

The workflow uses equal-weight monthly division means only when every selected
division is present, excludes incomplete calendar years, and uses fixed thresholds
of <= -2 and <= -4. Overrides require a new reviewed workflow version. 
The canonical division list is ascending, distinct positive integers.
The parser requires date,division,pdsi columns and first-of-month dates.

For the bundled fixture, 1992 and 2024 are excluded and 43 complete annual rows
remain. CSV output uses fixed column order, UTF-8, LF, date-only ISO dates and
12 decimal places. Repeated runs in the same locked environment must produce
identical CSV bytes. Run IDs, timestamps, local paths and Git dirty state can vary.
See examples/expected/drought_summary/README.md for the independent references and
cross-platform tolerances; no external independent reviewer is implied.

Maintainers use the checks in [maintainer delivery](maintainer_delivery.md).
Tests block Python HTTP/socket entry
points to catch accidental requests, exercise scientific references and prove
missing/mismatched authorization creates no run directory. The runner itself does
not establish OS-level network isolation; the offline verifier reports externally
established network evidence separately. The runner never
calls the live NOAA loader or imports arbitrary workflow-supplied code.
