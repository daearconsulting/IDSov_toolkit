# Steward review and local authority (M2)

M2 adds governed release requests, deterministic policy outcomes, scoped local
authorities and recorded decision histories. M3 now adds [authorized packaging](authorized_export.md) using these checks. The built-in
drought runner remains restricted to the known synthetic fixture and explicit
simulation mode. Neither an audit score, PUBLIC classification nor an unrecorded
JSON claim grants permission.

## Fictional walkthrough

Run the local drought walkthrough first, using a **new scope and run after the M2
code changes**. M2 execution scopes are idsov-execution-scope-v2; older scopes and
M1 runs must be regenerated, not relabeled. The walkthrough now includes explicit
registry initialization and recording the fictional execution decision.

The following PowerShell commands assume $runDir is the resulting completed run
and use the fictional River profile only:

```powershell
$governance = @(
  '--config', 'config/teaching_example.yaml',
  '--policy', 'config/policies/teaching_river.yaml',
  '--registry', 'outputs/local_authority',
  '--simulate'
)
$runDir = 'outputs/local_runs/run-<id>'
'{"title":"Synthetic classroom drought summary"}' | Set-Content -Encoding utf8 outputs/release_metadata.json
python -m toolkit.cli request-release @governance --run $runDir --artifact annual --recipient fictional_classroom_partner --purpose classroom_drought_summary --metadata outputs/release_metadata.json --output outputs/release_request.json
python -m examples.authorizations.simulate_release --request outputs/release_request.json --output outputs/release_decision.json --simulate
python -m toolkit.cli check-decision @governance --run $runDir --request outputs/release_request.json --decision outputs/release_decision.json
```

The check above fails: the candidate claim has not been recorded. Intake then
checks the current registry and policy before storing it:

```powershell
python -m toolkit.cli record-decision @governance --run $runDir --request outputs/release_request.json --decision outputs/release_decision.json
python -m toolkit.cli check-decision @governance --run $runDir --request outputs/release_request.json --decision outputs/release_decision.json
```

An allow result means the local checks passed **at that moment**, in this fictional
exercise. M3 adds the export command described in the packaging guide. Artifacts stay pending; review and
approval are separate records. inspect-decision --id <authorization_id> shows a
stored claim, explicitly without asserting it is currently effective.

To revoke, copy authorization_id from release_decision.json into the next command:

```powershell
python -m examples.authorizations.simulate_release --request outputs/release_request.json --output outputs/release_revocation.json --decision revoked --supersedes '<authorization_id>' --simulate
python -m toolkit.cli record-decision @governance --run $runDir --request outputs/release_request.json --decision outputs/release_revocation.json
python -m toolkit.cli check-decision @governance --run $runDir --request outputs/release_request.json --decision outputs/release_decision.json
```

The original approval now fails with AUTHORIZATION_SUPERSEDED. The revocation
itself evaluates to DECISION_REVOKED. Candidate decisions are immutable by ID and
request/scope roots are unique. Explicit reauthorization must supersede the current
record with fresh evidence; creating another root cannot bypass a revocation.
Helpers produce fictional claims only and require --simulate. Real authority must
never be inferred from them.

## Policy and authority checks

Policy outcomes are allow, deny and requires_review, with stable reason codes.
Allow from evaluate_policy only means the scope is permitted for an authorized
decision; it does not substitute for a recorded decision. River requires explicit
approval. Mountain additionally returns GOVERNANCE_UNRESOLVED and cannot receive an
approved release until its policy is deliberately resolved through governance.
Free-text request conditions return UNSUPPORTED_CONDITIONS; there is no automatic
exception mechanism or expression execution. Missing purposes, recipients or
classifications are denied. Classifications have no universal ordering.

The local registry binds exactly one policy digest. Grants name authority ID,
role, OS principal, permitted actions, purposes, recipients, artifact IDs,
classifications, active state, valid_from and optional expiry. Grant scope cannot
exceed the policy's authority/action, purpose, recipient or classification scope.
Product IDs are explicit; execution permission must cover every generated product,
while release permission covers only selected products. Registry edits are read
on each check. An inactive, expired, future-dated or insufficient grant denies use.

An authorization must match the exact action, scope digest, registry ID and mode,
have evidence, and be currently valid. Future issuance and expiry at or before now
are denied. Issuance must fall after the grant's start. A stored record must match
the supplied record byte-for-byte in canonical form. Authorizations cannot be
altered or overwritten through the API.

SQLite transactions serialize decision intake. A scope/action has one root and
each record has at most one successor. Missing, cross-scope and backwards-dated
predecessors are rejected. Any successor invalidates its predecessor permanently;
expiry of a successor cannot revive an older approval. Revocation remains effective
regardless of its optional expiry. A new explicit decision may supersede it.

The runner checks the execution decision before creating a run directory and
again before declaring completion. Revocation or expiry during analysis yields a
failed run with no releasable artifact inventory. Release review conservatively
requires the source run's execution authorization to remain current as well; an
expired or superseded execution approval requires a newly authorized run. This
release does not implement a historical-permission exception process.

## Release binding and provenance

request-release verifies the completed run, policy/workflow/scope consistency,
current recorded execution approval, staged input, complete output inventory,
lineage references, classification and all artifact bytes. Paths must remain within
the run directory; symlinks are rejected. Failed/incomplete runs are ineligible.

The output is a ReleaseReview envelope: the existing M0 ReleaseRequest plus the
canonical complete Run digest. The authorization scope is the **envelope digest**,
so changes to metadata, recipients, purpose, conditions, artifact selection, policy,
run record or lineage require a new decision. Bare M0 release requests are not
accepted by M2 intake. No automatic schema migration grants authorization.

run_lineage in toolkit.provenance provides an additive local graph; legacy
ProvenanceRecord and ProvenanceCatalog serialization and teaching safeguards are
unchanged. Local paths, registry principals and private evidence references must
not be copied automatically into a public release. M3 rechecks authorization and creates an allowlisted export snapshot.

## Operational provisioning and trust boundary

Simulation registries must have simulation: IDs and fictional: principals.
Operational mode rejects those identities and teaching configurations. The current
CLI producer/runner is synthetic-only; M2's underlying registry/authorization
checks provide the operational storage boundary for later reviewed workflows.
Do not disable the runner's synthetic check to deploy a real-data workflow.

Provisioning is a Nation-directed task. Select the actual governing policy,
identity/role mapping, evidence process and a steward-controlled storage location.
There is no automatic Nation authority discovery or self-service role assignment.
init-registry copies an explicitly supplied definition into a new directory and
creates an empty decision database. It never replaces an existing store. Registry
administrators must review all principals and scope before using it operationally.

Operational intake compares the issuer's principal with the current OS identity:
uid:<uid> on POSIX or the Windows SID. It does not trust environment variables or a
typed username. Readers can evaluate recorded decisions; only an authorized OS
principal with write access can import decisions. Directory access may be granted
read-only to analysts through OS administration; the CLI does not change ACLs.

Operational checks fail closed if ownership or permissions cannot be established.
On POSIX, the store, its members and ancestors must have trusted ownership and no
group/other write access. The initial store requests directory 0700 and files 0600.
On Windows, native security APIs examine SID ownership and explicit allow entries:
unrelated principals must not have store/member write rights or ancestor rights
that could replace the protected store. Deny rules do not relax this conservative
allow-entry check. The store owner, SYSTEM, Administrators and TrustedInstaller are
privileged trusted principals. Unsupported access-control entry types and permission-inspection failures deny operation; the
application does not silently repair permissions. Use a local protected filesystem;
network shares and remote/multiuser identity services are not validated here.

This is a local OS trust model, not digital signature authentication. Steward and
privileged administrator access can change policy, registry or database files.
The software cannot prove those people have a Nation's authority; governance and
provisioning establish that fact. It cannot prevent arbitrary copying, undo past
sharing, or make a policy decision atomic with an external action. M3 must hold the
appropriate store boundary while rechecking and publishing exports.

Use update-registry for registry edits concurrent with exports; M3 serializes it
with decision intake and publication. Direct privileged file edits remain outside
that protocol. See the authorized packaging guide for the precise boundary.
