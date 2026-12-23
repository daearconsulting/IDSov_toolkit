# W1 Windows teaching packaging proof

The directory-build candidate includes Python; it is not a production release, W2 desktop interface
or ArcGIS toolbox.                                                                                   

## Candidate and build

The application includes `idsov-engine.exe`, CPython 3.12.12, the small locked
NumPy/pandas/YAML/requests workflow closure, native libraries, fictional assets,
forms, guides, source and license notices. No host Python, Conda, Git, ArcGIS or
cloud account is needed by the executable. Copy the whole directory. It is not
a copied virtual environment or self-extracting one-file runtime. The normal
package dependencies are unchanged for compatibility; this delivery uses its own
smaller closure and excludes notebook/GIS/plotting stacks.

Build with Windows x64 CPython 3.12.12. The proof currently uses the conda-forge
base interpreter selected by existing CI. Its conda metadata and cached
`info/licenses` files must remain available: the build matches binary origins to
base-package notices and stops for missing non-public-domain notices. Installed
wheel licenses and original toolkit source are also included. A different base
distributor requires separate compatibility and notice review.

Online preparation fetches the existing hashed 21-wheel build lock, including
PyInstaller 6.22.3; it does not choose different versions:

```powershell
python scripts/fetch_locked_wheels.py --lock delivery/windows/cp312-build.json --pins delivery/windows/cp312-build.pins --wheelhouse work/windows-wheels
```

The build itself uses only local hash-locked wheels in a new isolated environment:

```powershell
python scripts/build_windows_app.py --wheelhouse work/windows-wheels --work work/windows-build --destination work/idsov-windows-proof.zip
python scripts/verify_windows_app.py --app work/windows-build/dist/IDSov --work work/windows-local-check
```

Use new build/destination/test paths. Logs, source identity, lock, manifest,
binary origins, notice index and size/timing reports are retained. Build-work
size is an observed total, not peak temporary-space or RAM evidence. Different
native build hosts may produce different bytes. 
The application verifies its exact inventory and binds executable/runtime
bytes into workflow provenance.                                                      

For helper testing from Explorer, `Start teaching demo.cmd` invokes the bundled
engine and requires the exact text `SIMULATE`. It writes to a new local
`IDSov/Exercises` folder. It never accepts real inputs or issues real approval.
Technical commands support preflight, guided-demo, proof and runtime evidence.

## Verification boundaries

The local Python-driven verifier copies the application twice to paths with
spaces and non-ASCII characters, makes host Python variables unusable, verifies
the bundled Python DLL, scientific references/repeated CSVs, pending artifacts,
consent denial, exact simulated export, tamper/revocation and modified-app rejection.
This report always leaves clean-machine and OS-offline acceptance unverified.

Use a separately provisioned maintainer Windows Sandbox host for the clean gate:

```powershell
./scripts/test_windows_sandbox.ps1 -AppRoot work/windows-build/dist/IDSov -Work work/clean-windows-proof
```

The harness does not install any features or change host accounts, adapters or
security settings. Its `.wsb` disables networking and unnecessary redirections;
candidate/harness mappings are read-only and only a dedicated evidence output is
writable. Inside the disposable guest, bootstrap creates a standard test account,
runs the test as that account, preserves reports and shuts down only the guest.
The guest checks account groups, active non-loopback interfaces and external
Python/Conda/Git/ArcGIS indicators before exercising two application locations,
missing consent, independent references, pending state, tamper and revocation.
Host results include configuration/candidate-manifest hashes. No participant data
or live user accounts are used

Missing reports, wrong account, active interfaces, unexpected development tools, timeout or failed
exercise cannot become a pass. The guest test can also run on an externally
provisioned clean VM with its image/isolation evidence recorded separately.                                  

The `windows-delivery.yml` workflow builds and runs relocation checks on a
Python-equipped Windows runner. The clean job is explicit manual dispatch only,
on a separately provisioned runner labeled `idsov-disposable-sandbox`. Never execute
untrusted fork/PR code on that self-hosted machine.

## Remaining gates

Candidates are unsigned. Trusted distribution/signing and endpoint-policy
acceptance are release gates; never bypass Windows warnings or weaken controls.
Record each candidate's exact reports. Clean-image execution, RAM/peak space,
physical printing/accessibility, participant usability, actual licensed ArcGIS and
independent human review remain unestablished until tested. Consult
[the support matrix](pilot_support_matrix.md) and [pilot acceptance](pilot_acceptance.md).
The desktop interface and ArcGIS pilot remain W2/W3 work; an offline runtime does
not establish offline availability of an Esri license.
