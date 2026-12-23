# Maintainer and technical-helper delivery guide

Audience: people preparing, testing or supporting the software. Program staff
start with [the operator guide](operator_start.md). Do not turn a successful build into a field-readiness,
Nation authorization, release or certification claim.

## Responsibility and supported scope

Agree who supplies technical help, who maintains a build, and who has Nation
authority. These may be different people; legitimate combined roles are defined
locally.                                                                     
Established delivery is a source checkout or platform-specific wheel bundle,
with separately installed base Python. W1 also implements a runtime-inclusive
[Windows teaching proof](windows_packaging.md) for technical testing; its clean
standard-user offline gate is not passed. The W2 desktop interface and ArcGIS
toolbox remain planned, not field-validated. Do not install the toolkit into
Pro's default Python environment, change a user's firewall/adapters, require a new
cloud account, or ask them to bypass operating-system warnings.

The [support matrix](pilot_support_matrix.md) distinguishes existing evidence
from untested targets. [Pilot acceptance](pilot_acceptance.md) defines evidence
needed before broader claims. Forms are usable without the runtime.

## Prepare a source environment while connected

Use the repository's `environment.yml` for development or teaching convenience.
From a shell with Conda available, at the repository root:

```console
conda env create -f environment.yml
conda activate tribal-data-sovereignty
pip install -e .
```

Creating this environment may download packages. The environment includes notebook tools;
open `jupyter lab` and select its kernel when facilitating the 13 lessons 00-12.
Confirm the fictional teaching configuration is selected before execution.

For maintainers running automated checks, additionally install the development
tools and use a new synthetic lesson-12 output directory for each run:

```powershell
pip install -e ".[dev]"
$env:IDSOV_CONFIG = 'config/teaching_example.yaml'
$env:MPLBACKEND = 'Agg'
$env:IDSOV_LESSON12_OUTPUT = Join-Path $env:TEMP ('idsov-lesson12-' + [guid]::NewGuid().ToString('N'))
python -m pytest -q
python -m pytest --nbmake Notebooks --nbmake-timeout=180 -q
ruff check toolkit tests scripts
```

These are maintainer checks. Run only synthetic
fixtures in public CI. Never upload working data, local authority stores or
private evidence as build artifacts. Exercise fresh kernels and preserve source
notebooks without saved outputs.

## Build reviewed offline bundles while connected

Use CPython 3.12.12, pip 25.2, setuptools 80.9.0, wheel 0.45.1 and packaging 25.0
in the build environment. Use existing reviewed locks. From the source repository:

```powershell
python scripts/fetch_locked_wheels.py --lock locks/cp312-windows-x64.json --wheelhouse work/win-wheels
python scripts/build_offline_bundle.py --target windows-x64 --lock locks/cp312-windows-x64.json --wheelhouse work/win-wheels --destination outputs/idsov-windows-candidate.zip
```

Fetching wheels needs connectivity. Building uses the existing reviewed inventory
and never downloads dependencies. Choose a new destination for each build. For
Linux use `cp312-linux-x64.json` and `linux-x64` for this.

Dependency changes are a separate review: edit the platform pins, use
`scripts/lock_offline_dependencies.py` with `--fetch` and a new output-lock path,
inspect metadata/closure/hashes, then deliberately replace the reviewed lock.
Keep exact native-wheel filenames and hashes; do not accept source distributions
or remove hash requirements to make an installation pass.

New bundles include the operator start page and its self-contained printable
HTML copy, blank forms, helper instructions, acceptance documents, exact wheels,
synthetic assets and lesson 12. They do not include the other 12 notebooks, a
base Python installer, a standalone Windows executable or an ArcGIS adapter.
Older immutable bundles retain their original contents and evidence.

Keep `operator_start.md` and its static printable HTML copy in step when editing
staff instructions. The HTML must remain local, script-free and free of remote
fonts/styles/resources. Check its content and printing as part of D02/D03.

## Verify, transfer and assist installation

Use [the assisted offline installation procedure](offline_install.md). Transfer
the candidate and expected digest through a locally approved trusted process.
Do not run an untrusted downloaded script as the first verification step.

The current bundle is a directory of wheels and assets, not a movable runtime.
Preserve its base interpreter. Use new installation/exercise directories outside
the verified bundle; do not alter the user's other Python or Esri environments.
Have the helper run [readiness and the guided example](operator_readiness.md).
Confirm the expected denials and explain the report to staff using the operator
guide. Preserve evidence after failure and use a new exercise path after repair.

Before handing over work, record the actual machine, runtime, build identity,
installation path, evidence path, support contact/process and unresolved issues.
Record download/installed/temporary sizes, memory and launch time when measured. 
No backup/restore utility or packaged-app uninstaller is implemented yet. 
Keep a Nation-approved manual custody and backup process.

## CI, isolation and evidence

The existing workflow runs Windows and Linux tests/notebooks and separate offline
bundle jobs. Linux CI establishes a network namespace with loopback only before
installation and reproduction. Windows no-index installation does not prove OS-wide network isolation. A future
Windows packaging check must test the actual packaged app on a supported clean
host with approved external isolation.

See [historical reproduction evidence](reproduction_status.md) and the support
matrix. Re-run relevant checks for changed builds. Mock ArcPy tests cannot replace
an actual licensed Pro session.

## Distribution, maintenance and review

Record source identity/dirty state, bundle hash, runtime/dependency identities,
commands, observations and limits. Keep existing artifacts and reviewer records
under their original identities.                                                

Signing and a trusted distribution channel for a future Windows application are
not provisioned by this repo. Determine an approved release owner, signing/source
verification process and support arrangement before broader delivery. 

Scientific, governance and usability review remains pending. Later reviewers
use [reproducibility](reproducibility.md) and [pilot acceptance](pilot_acceptance.md)
to record actual decisions separately from automated checks.                                           