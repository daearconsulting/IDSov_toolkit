# Offline installation and operation (2.0.0rc1)

Supported bundles target **CPython 3.12.12**, Windows x64 or Linux x86_64 with
glibc >= 2.28. An approved base Python installation is a prerequisite; the ZIP
contains Python wheels, not an operating system or Python installer. Keep that
base interpreter available while its virtual environment is in use.

Each bundle includes exact platform wheel hashes, the toolkit wheel and source,
synthetic fixture, two fictional policy/registry profiles, independent static
references, lesson 12, operator guides, and standard-library installation scripts.
No working nation.yaml, private data, existing outputs, reviewer identities or
actual authorization records are included. Runtime, installer and notebook
packages are pinned; this is not a general-purpose environment for every example
in a separate research repository.

## Prepare while connected

Maintainers use CPython 3.12.12 and pip 25.2, setuptools 80.9.0, wheel 0.45.1 and
packaging 25.0. Fetch the **existing reviewed lock**, then build without resolving
or downloading dependencies:

```powershell
python scripts/fetch_locked_wheels.py --lock locks/cp312-windows-x64.json --wheelhouse work/win-wheels
python scripts/build_offline_bundle.py --target windows-x64 --lock locks/cp312-windows-x64.json --wheelhouse work/win-wheels --destination outputs/idsov-2.0.0rc1-windows-x64.zip
```

For Linux, use cp312-linux-x64.json and target linux-x64. The preparation tool can
fetch that platform's wheels from Windows; native execution still must be tested
on Linux. Builds accept only the exact reviewed wheel inventory and hashes.

Changing dependencies is a separate review: edit the platform .pins file, run
lock_offline_dependencies.py with --fetch and a **new output lock path**, inspect
wheel metadata/dependency closure and review the resulting hashes before replacing
the reviewed lock. No command silently updates the current lock. Pins are not a
substitute for wheel hashes. Platform locks include native wheels, their exact
filenames and SHA-256 digests; source distributions are not accepted.

## Transfer and verify

Transfer the ZIP and its digest through a Nation-approved process. Obtain the
expected digest through a trusted channel. A checksum shipped beside a modified
archive does not independently authenticate its author. Before running bundled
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

Activate the new environment or invoke its interpreter explicitly. Use demo/ as
the asset root for the local and steward guides. The complete simulated sequence
is also available through toolkit.demo.run_demo(asset_root, new_workspace), which
always loads fictional configurations explicitly and ignores IDSOV_CONFIG.

Lesson 12 is in demo/Notebooks/. It can execute via nbclient without a browser.
If using an existing notebook UI, select the installed venv kernel deliberately.
IDSOV_LESSON12_OUTPUT optionally chooses the **synthetic output location only**;
it cannot select a working Nation configuration. The verification script places
lesson outputs outside the verified bundle.

The runner still accepts only the known synthetic fixture. Simulated decisions,
authority definitions, packages and reports do not establish real research or
sharing approval. Package verification establishes integrity, not current authority.
See steward_review.md and authorized_export.md for expiry, revocation, permitted
metadata and operational storage boundaries.

## Prove network independence

--no-index is an installation control, not OS network isolation. The verifier
reports network isolation only when it observes a Linux network namespace with
loopback as its sole interface. --require-os-isolation refuses to proceed without
that evidence **before installation**. CI creates a fresh namespace, brings up
loopback for the notebook kernel, then performs installation and execution inside
it. No application network interface is available there.

Windows CI performs clean no-index installation, execution and native ACL/staging
checks. It does not claim OS-wide network isolation. For a Windows deployment,
use an approved isolated VM or administrator-managed network controls and record
that external evidence separately. Do not turn off the user's adapters or change
firewall rules as part of these scripts.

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
  overwrite prior review evidence or reuse a failed run as a release candidate.

A steward and operator should jointly inspect the report, denied actions, lineage,
scientific limits and remaining governance decisions. The independent reviewer
procedure and human sign-off template are in reproducibility.md. Store local
reports according to the relevant governance policy; do not upload authority
stores or working data as CI artifacts.

The current implementation/verification record is in reproduction_status.md.
Linux namespace boundaries are described in the [unshare manual](https://man7.org/linux/man-pages/man1/unshare.1.html).
