# Readiness commands: local-helper reference (M5)

This guide supports a fictional synthetic exercise; completing it does not 
confer real authorization by any Tribal Nation.
Staff use [the start page](operator_start.md); this is the helper's command
reference. [The support matrix](pilot_support_matrix.md) separates those
records from future Windows application and ArcGIS targets.

Use the prepared environment described in [assisted installation](offline_install.md).
Source preparation is in [maintainer delivery](maintainer_delivery.md). From
the repository root, run:

```console
idsov preflight --assets-root . --workspace ../idsov-exercise-01 --simulate
idsov guided-demo --assets-root . --workspace ../idsov-exercise-01 --simulate
```

From an extracted M5 bundle root use `--assets-root demo` instead. Older M4
bundles retain their original commands and do not contain the new M5 CLI.

Use an explicit absolute assets root when outside that directory. The parent of
the new workspace must exist. Do not use an existing workspace: commands refuse
overwrite/resume so earlier evidence is preserved. The exercise ignores
`IDSOV_CONFIG` and explicitly selects fictional policies. No download is needed.

Preflight emits JSON and returns 0 when its local prerequisite checks pass, or
2 when they fail. It reads asset hashes, fictional policy bindings, the known
synthetic fixture, workflow definition, dependency presence, and destination
availability. It creates no files. To compare exact
workflow dependency versions, add `--lock <runtime-lock.json>`; without this
option, dependency presence is checked. Use a previously established matching lock, 
not a freshly captured lock as proof of independent reproducibility. 
Hashes detect differences against the local inventory. 
Authorization is checked again by the workflow/export path.

The guided command requires `--simulate`. It prints progress to stderr and one
machine-readable final report to stdout. It runs the existing demonstration:
fictional authority setup -> two local synthetic runs -> blocked unrecorded export
-> simulated release decision and package verification -> tamper rejection ->
revocation rejection. The second fictional policy must require review. The report is saved as
`<workspace>/demo-report.json`; scientific artifacts retain pending status.

For failures, inspect the structured preflight check's `detail` and `remedy`, or
the CLI diagnostic category and original reason. Missing assets require restoring
the verified teaching bundle. Existing destinations require a new path. Access
failures require steward provisioning review. Expired, revoked, superseded or
unrecorded decisions require steward action; never edit records, permissions or
policy to force a successful result. Failed runs may leave evidence in the
workspace; preserve it and retry in a new directory after correcting the cause.
Unexpected internal failures may still produce a traceback; report those with
private local paths removed.

Independent reviewers should later follow [reproducibility](reproducibility.md)
and [pilot acceptance](pilot_acceptance.md) and complete the relevant
human review record. Automated completion leaves `independent_human_review` as
`not_performed`.                                                       
