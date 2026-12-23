# Assisted offline installation (2.0.0rc1)

Audience: a local technical helper or maintainer preparing the current wheel
bundle. Staff use [the start page](operator_start.md). 
This procedure is not a standalone Windows app or
an ArcGIS Pro installation; both interfaces are planned and untested.

Supported bundles target **CPython 3.12.12**, Windows x64 or Linux x86_64 with
glibc >= 2.28. An approved base Python installation is a prerequisite; the ZIP
contains Python wheels. Keep that base interpreter available while its virtual 
environment is in use.

Each bundle includes exact platform wheel hashes, the toolkit wheel and source,
synthetic fixture, two fictional policy/registry profiles, independent static
references, lesson 12, operator guides, and standard-library installation scripts.
No working nation.yaml, private data, existing outputs, reviewer identities or
actual authorization records are included. Runtime, installer and notebook
packages are pinned; this is not a general-purpose environment for every example
in a separate research repository.

## Obtain a prepared bundle

The helper obtains the matching candidate and expected digest through the agreed
trusted process. Bundle building, dependency review and source/CI setup are in
[maintainer delivery](maintainer_delivery.md); staff need not perform them.
Example filenames below refer to a 2.0.0rc1 candidate; use the exact filename and
digest recorded for the candidate being checked. Older bundles retain their
original commands and contents. New builds also include blank forms and the
locally printable staff guide.

## Transfer and verify

Transfer the ZIP and its digest through a Nation-approved process. Obtain the
expected digest through a trusted channel. Before running bundled
scripts, verify the ZIP with a trusted local tool:

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\idsov-2.0.0rc1-windows-x64.zip
```

A maintainer/reviewer with the trusted repository can perform the complete check
without manually extracting anything:

```powershell
python scripts/verify_offline_bundle.py --bundle outputs/idsov-2.0.0rc1-windows-x64.zip --sha256 '<trusted ZIP digest>' --work work/independent-windows-check
```

Use a new work directory. The script verifies every bundle member before creating
a fresh venv, installs only local hash-locked wheels with --no-index, --no-deps and
--require-hashes, runs pip check, confirms the exact installed package set, imports
native scientific libraries, runs an independent CSV/package comparison and
executes lesson 12 with a fresh kernel. The reproduction subprocess uses -I and
must import the toolkit from the new environment, not the checkout or bundled
source snapshot. Logs and verification-report.json are written under the work
folder. No package is installed into the user's existing environments.

Alternatively, after trusted verification/extraction:

```powershell
python scripts/install_offline.py --bundle '<extracted bundle directory>' --environment work/idsov-venv --logs work/install-logs
work/idsov-venv/Scripts/python.exe -I '<extracted bundle directory>/scripts/reproduce_offline.py' --assets '<extracted bundle directory>/demo' --workspace work/reproduction
```

For this second example, scripts/install_offline.py is the trusted repository
script; the verified bundle also contains a copy. The environment and reproduction
workspace must be outside the extracted bundle and must not already exist. On
Linux, the venv interpreter is bin/python. Bundle verification refuses extra files,
missing files, symlinks, duplicate paths, traversal and changed hashes. Failed
installation leaves diagnostic files but never a passed report.

## Operate locally

Helpers activate the new environment or invoke its interpreter explicitly. Use
`demo/` as the asset root for [readiness and the guided exercise](operator_readiness.md)
in new builds. Older M4 bundles use their included reproduction script or
`toolkit.demo.run_demo(asset_root, new_workspace)`. Both paths explicitly choose
fictional configurations and ignore IDSOV_CONFIG. The source checkout's longer
local/steward walkthrough uses example helper modules absent from wheel bundles.

Lesson 12 is in demo/Notebooks/. It can execute via nbclient without a browser.
If using an existing notebook UI, select the installed venv kernel deliberately.
IDSOV_LESSON12_OUTPUT optionally chooses the synthetic output location only;
it cannot select a working Nation configuration. The verification script places
lesson outputs outside the verified bundle.

The runner still accepts only the known synthetic fixture.Package verification 
establishes package integrity, not current Tribal authority.
See steward_review.md and authorized_export.md for expiry, revocation, permitted
metadata and operational storage boundaries.

## Prove network independence

--no-index is an installation control. The verifier reports network isolation 
only when it observes a Linux network namespace with
loopback as its sole interface. --require-os-isolation refuses to proceed without
that evidence before installation. CI creates a fresh namespace, brings up
loopback for the notebook kernel, then performs installation and execution inside
it.                                                                    

Windows CI performs clean no-index installation, execution and native ACL/staging
checks. It does not contain OS-wide network isolation. For a Windows deployment,
use an approved isolated VM or administrator-managed network controls and record
that external evidence separately.                                                

## Troubleshooting and handoff

- Version/target mismatch: use the named CPython version and matching OS/architecture;
  do not regenerate the lock merely to make a validation failure disappear.
- Hash or missing-wheel error: quarantine the transfer and obtain a reviewed bundle.
  Do not remove --require-hashes or enable an index to complete the offline test.
- Native-library import failure: retain install.log and platform details; the
  platform bundle requires a new compatibility review.
- Kernel startup failure: inspect logs and confirm that the environment's Python is
  selected. The driver redirects IPython/Jupyter/cache directories to its workspace.
- Existing directory or decision conflict: choose a new work directory. Never
  overwrite prior review evidence.

A steward and operator should jointly inspect the report, denied actions, lineage,
scientific limits and remaining governance decisions. The independent reviewer
procedure and human sign-off template are in reproducibility.md. Store local
reports according to the relevant governance policy; do not upload authority
stores or working data as CI artifacts.

Use [the support matrix](pilot_support_matrix.md) for evidence boundaries and
[historical reproduction notes](reproduction_status.md) for the earlier baseline.
Later Windows application and ArcGIS checks are defined in
[pilot acceptance](pilot_acceptance.md); they have not been completed by this
installation procedure. Linux namespace setup is a maintainer concern, described
in [maintainer delivery](maintainer_delivery.md).
